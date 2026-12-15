"""One replacement at a time, never a chain. Inputs: oracle DLL, audio dir, output CSV.
Default manifest: ../数据/events.csv. Set --events to use another matching manifest.

Each file/depth/method row counts events. Exceptions: plain_tail, tail_changes,
changes and outside_pcm count individual channel samples, sse sums squared code
differences, and peak, worst, span and frames are maxima. Changes, sse, worst
and outside_pcm compare the 8-frame window to an ordinary edit. The suffix is
compared to the unedited render. outside_mask uses the full 24-bit plan.
any_* counts events over the union of three depths and repeats on all three rows.
above_40 uses the exact integer test 5*peak > 2*(q-1). A failed check aborts.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
from hashlib import sha256
from pathlib import Path
import struct
import subprocess
from tempfile import NamedTemporaryFile

import numpy as np

from core import digit
from engine import Engine
from four import load_cert, plan4, transfer

HERE = Path(__file__).resolve().parent
GAIN, PRE, WIN, POST = 57345, 4096, 8, 48000
CUT = PRE + WIN
DEPTHS = (16, 20, 24)
METHODS = ('four', 'packed', 'pair', 'bands')
WORD = 1 << 24
UNION = ('ordinary_open', 'plain_tail_events', 'outside_pcm_events', 'above_half', 'above_40')
MAXIMA = ('peak', 'worst', 'span', 'frames')
COUNTS = ('ordinary_open', 'plain_tail_events', 'plain_tail', 'moments_ok', 'state_ok',
          'tail_ok', 'tail_changes', 'above_half', 'above_40', 'outside_mask',
          'outside_pcm_events', 'outside_pcm', 'changes', 'sse', 'sse_lt_four', 'sse_gt_four')


def check(ok, detail):
    if not ok:
        raise ArithmeticError(detail)


def decode(path):
    ff = ['ffmpeg', '-v', 'error', '-nostdin']
    stereo = ['-ac', '2', '-ar', '48000']
    raw = subprocess.check_output(ff + ['-i', str(path), '-map', '0:a:0', '-t', '6'] +
                                  stereo + ['-f', 's32le', '-'])
    src = np.frombuffer(raw, dtype='<i4').reshape(-1, 2) >> 8
    raw_out = subprocess.check_output(ff + ['-f', 's32le'] + stereo +
                                      ['-i', '-', '-af', 'adeclick=method=save', '-f', 'f64le', '-'],
                                      input=(src << 8).tobytes())
    filtered = np.frombuffer(raw_out, dtype='<f8').reshape(-1, 2)
    check(len(filtered) >= len(src) > 0 and np.isfinite(filtered).all(), (path, 'length or NaN'))
    v = np.rint(filtered[:len(src)] * (1 << 23))
    dst = v.clip(-(1 << 23), (1 << 23) - 1).astype('<i4')
    return src, dst, len(filtered), int(np.count_nonzero(v != dst))


def events(src, dst):
    active = (src[:, 0] != dst[:, 0]) | (src[:, 1] != dst[:, 1])
    flags = np.pad(active, 1)
    edges = np.flatnonzero(flags[1:] != flags[:-1]).reshape(-1, 2)
    counts, selections = {}, []
    a, b = edges.T
    lengths = b - a
    eligible = (b >= PRE + np.maximum(WIN, lengths)) & (b + POST <= len(src))
    for name, mask in [('short', lengths < 4), ('exact', (4 <= lengths) & (lengths < 8)),
                       ('long', lengths >= 8)]:
        counts[name + '_all'] = int(mask.sum())
        counts[name + '_eligible'] = int((mask & eligible).sum())
        if name == 'exact':
            selections = edges[mask & eligible].tolist()
    return counts, selections


def targets(old, new):
    # Python integer dot products on the raw PCM input, independent of renderer state.
    result = []
    for c in (0, 1):
        d = [(int(a) - int(b)) * GAIN for a, b in zip(old[:, c], new[:, c])]
        result.append((sum(d), sum(i * z for i, z in enumerate(d))))
    return result


def make_plans(pos, words, goals, state_old, state_raw):
    plans = {k: {} for k in METHODS}
    plans['four'] = plan4(WIN, pos, state_old, state_raw)
    for c, (r, t) in enumerate(goals):
        # Convert the first moment to the 4-frame coordinate system only for inversion.
        a = words[8+c::2]
        b = tuple(w ^ plans['four'].get(8 + 2*i + c, 0) for i, w in enumerate(a))
        check(transfer(b, r % WORD, (t - 4*r) % WORD, reverse=True) == a, (pos, c, 'inverse'))
        for j, delta in [(12+c, 7*r - t), (14+c, t - 6*r)]:
            flip = words[j] ^ ((words[j] + delta) % WORD)
            if flip:
                plans['pair'][j] = flip
        for label in ('packed', 'bands'):
            u, v = r, t
            for k in range(24):
                # All first slots are even. Their partner accounts for the odd moment.
                block = ({15: 1, 19: 2, 23: 3}.get(k, 0) if label == 'packed'
                         else int(k >= 15) + int(k >= 19) + int(k >= 23))
                left, right = ((u - v) >> k) & 1, (v >> k) & 1
                for i, flip in ((2*block, left), (2*block + 1, right)):
                    if flip:
                        j = 2*i + c
                        bit = 1 << k
                        z = -bit if words[j] & bit else bit
                        u -= z
                        v -= i*z
                        plans[label][j] = plans[label].get(j, 0) | bit
            check(u % WORD == v % WORD == 0, (pos, c, label, 'residue'))
    return plans


def check_words(words, plan, q, goals, key):
    # Signed changes of the retained A words, not XOR magnitudes.
    delta = [((w ^ plan.get(j, 0)) % q) - (w % q) for j, w in enumerate(words)]
    for c, (r, t) in enumerate(goals):
        z = delta[c::2]
        check((sum(z)-r) % q == (sum(i*x for i, x in enumerate(z))-t) % q == 0,
              (*key, c, 'compensation moments'))
    return max(map(abs, delta))


def trial(eng, src, dst, gains, start, stop):
    pos = stop - WIN
    origin = pos - PRE
    x = src[origin:stop+POST]
    y = x.copy()
    pad = start - pos
    y[PRE+pad:CUT] = dst[start:stop]
    old, new = x[PRE:CUT], y[PRE:CUT]
    goals = targets(old, new)
    words = tuple(digit(pos, j//2, j%2) for j in range(2*WIN))
    result = {}
    for bits in DEPTHS:
        q = 1 << (40 - bits)
        def render(samples, time, initial=(0, 0, 0, 0), tape=None):
            return eng.run(samples, gains[:len(samples)], bits, time, initial, tape, hi=True)
        _, entry = render(x[:PRE], origin)
        o, base = render(old, pos, entry)
        e, plain = render(new, pos, entry)
        for c, (r, t) in enumerate(goals):
            # Recent and older state differences must be 8*r-t and 7*r-t.
            for lag in (0, 1):
                j = 2*c + lag
                check((base[j]-plain[j] - ((WIN-lag)*r-t)) % q == 0,
                      (start, bits, c, lag, 'raw moments'))
        if bits == 16:
            plans = make_plans(pos, words, goals, base, plain)
        original, terminal = render(x, origin)
        raw, _ = render(y, origin)
        check(np.array_equal(original[PRE:CUT], o) and np.array_equal(raw[PRE:CUT], e) and
              np.array_equal(original[:PRE], raw[:PRE]), (start, bits, 'ordinary splice'))
        plain_tail = int(np.count_nonzero(original[CUT:] != raw[CUT:]))
        for label, tape in plans.items():
            key = (start, bits, label)
            peak = check_words(words, tape, q, goals, key)
            support = {j//2 for j in tape}
            span = WIN - min(support, default=WIN)
            local, state = render(new, pos, entry, tape)
            check(state == base, (*key, 'window state'))
            cont, last = render(y, origin, tape={2*PRE+j: v for j, v in tape.items()})
            tail = int(np.count_nonzero(cont[CUT:] != original[CUT:]))
            check(last == terminal and not tail and np.array_equal(cont[:PRE], original[:PRE])
                  and np.array_equal(cont[PRE:CUT], local), (*key, 'continuous render'))
            d = local.astype('i8') - e
            outside = int(np.count_nonzero(d[:pad]))
            if label == 'four':
                check(5*peak <= 2*(q-1) and span <= 4 and not d[:-4].any(), (*key, 'four'))
            elif label == 'pair':
                check(span <= 2 and not d[:-2].any(), (*key, 'pair'))
            else:
                check(2*peak <= q, (*key, 'eight'))
            sse = int((d*d).sum())
            reference = sse if label == 'four' else result[bits, 'four']['sse']
            result[bits, label] = dict(
                ordinary_open=int(plain != base), plain_tail_events=int(plain_tail != 0),
                plain_tail=plain_tail, moments_ok=1, state_ok=1, tail_ok=1, tail_changes=tail,
                peak=peak, above_half=int(2*peak > q), above_40=int(5*peak > 2*(q-1)),
                frames=len(support), span=span, outside_mask=int(span > stop-start),
                outside_pcm_events=int(outside > 0), outside_pcm=outside,
                changes=int(np.count_nonzero(d)), sse=sse, worst=int(abs(d).max()),
                sse_lt_four=int(sse < reference), sse_gt_four=int(sse > reference))
    return result


def run_file(args):
    path, manifest, library = args
    load_cert(HERE / 'pairs.bin')
    eng = Engine(library)
    src, dst, size, clips = decode(path)
    counts, windows = events(src, dst)
    counts.update(frames=len(src), ff_frames=size, clips=clips,
                  src_sha=sha256(src.tobytes()).hexdigest(), ff_sha=sha256(dst.tobytes()).hexdigest())
    for name, value in counts.items():
        check(str(value) == manifest[name], (path.name, name, value, manifest[name]))
    gains = np.full(CUT + POST, GAIN, dtype='<i4')
    coords = sha256()
    lengths = {f'n{n}': 0 for n in range(4, 8)}
    totals = {(b, m): dict.fromkeys(COUNTS + MAXIMA, 0) for b in DEPTHS for m in METHODS}
    union = {m: dict.fromkeys(['any_' + k for k in UNION], 0) for m in METHODS}
    for start, stop in windows:
        coords.update(struct.pack('<II', start, stop))
        lengths[f'n{stop-start}'] += 1
        res = trial(eng, src, dst, gains, start, stop)
        for key, values in res.items():
            row = totals[key]
            for k in COUNTS:
                row[k] += values[k]
            for k in MAXIMA:
                row[k] = max(row[k], values[k])
        for m in METHODS:
            for k in UNION:
                union[m]['any_' + k] += int(any(res[b, m][k] for b in DEPTHS))
    return [dict(file=path.stem, depth=b, method=m, q=1 << (40-b), events=len(windows),
                 **lengths, **v, **union[m], intervals_sha=coords.hexdigest())
            for (b, m), v in totals.items()]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('library', type=Path)
    parser.add_argument('audio', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--events', type=Path, default=HERE.parent / '数据' / 'events.csv')
    parser.add_argument('--jobs', type=int, choices=range(1, 5), default=2)
    args = parser.parse_args()
    with args.events.open('r', newline='', encoding='utf-8-sig') as f:
        manifest = list(csv.DictReader(f))
    lookup = {r['file']: r for r in manifest}
    paths = sorted(p for p in args.audio.iterdir() if p.suffix.lower() in ('.wav', '.flac', '.mp3'))
    check(len(lookup) == len(manifest) == len(paths) > 0 and set(lookup) == {p.stem for p in paths},
          'manifest and audio stems must match exactly')
    check(args.out.suffix.lower() == '.csv' and args.out.resolve() != args.events.resolve(), 'output path')
    tasks = [(p, lookup[p.stem], args.library) for p in paths]
    rows = []
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        for group in pool.map(run_file, tasks):
            print(group[0]['file'], group[0]['events'], flush=True)
            rows.extend(group)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode='w', dir=args.out.parent, encoding='utf8', newline='', delete=False) as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    Path(f.name).replace(args.out)
    print('files', len(paths), 'events', sum(r['events'] for r in rows if r['depth'] == 16
                                              and r['method'] == 'four'), 'rows', len(rows))


if __name__ == '__main__':
    main()

