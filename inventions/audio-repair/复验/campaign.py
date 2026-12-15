"""One batch per recording, from time zero, for *selected* edits only.

From 二审 (Windows, Python 3.12, NumPy, FFmpeg):
py -3.12 -B 交付/复验/campaign.py 工作/engine2.dll 工作/opt/cascade.dll 新样本/audio 外验/audio 终验/audio rerun.csv --jobs 3
Compile oracle.cpp and cascade.cpp separately as shared libraries. Manifests
events.csv and census.csv live in 数据, 数据/唱片 and 数据/终验 respectively.

One row per source. All positions are 48 kHz stereo frames; intervals are
half-open. all_diff_span counts frames from the first through the last
filter difference, INCLUDING gaps. This is a length, not another render.
The fixed and safe methods each patch an independent copy of the same old
int32 cache. write_bytes is the sum of actual slice sizes for ONE method,
all three depths. It excludes copies for verification, checkpoint preparation,
source samples and mask data. checkpoint_bytes stores start and stop error
states for all depths as int64, not an index. One mask record per interval
per method, shared across depths: two uint32 positions, eight uint32 words.
The full-render verifier expands each tape into a dense mask in Engine.run.
None of these byte counts measure disk traffic, speed or allocator overhead.

gap_diff compares to old PCM over the entire complement (prefix and suffix
included). plain is the ordinary continuous batch, without any compensation.
patch_diff compares cached patches with a single continuous compensated run.
vs_old counts samples with new output codes anywhere in that run.
Each counts individual channel samples, not frames. For sse, peak and changes
the reference is instead an ordinary LOCAL edit from the same old entry
state. Each protection test compares safe vs fixed on one interval, channel
and depth. *_better counts strictly improved tests; better_events counts
intervals with any strict improvement. state_checks counts (method, depth,
interval); inverse_checks counts (method, channel, interval). The state
check compares all four stereo state components at once. Any violation
aborts before writing. Hashes use little-endian words.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
from hashlib import sha256
from pathlib import Path
from struct import Struct
from tempfile import NamedTemporaryFile

import numpy as np

from cascade import Cascade
import census as c
from core import digit
from engine import Engine
from four import plan4, transfer


HERE = Path(__file__).resolve().parent
METHODS = ('fixed', 'safe')
RECORD = Struct('<II8I')
COORD = Struct('<II')
ZERO = (0, 0, 0, 0)


def digest(x):
    return sha256(x).hexdigest()


def read_csv(path):
    with path.open(newline='', encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))


def inputs(args):
    groups = [('C', 24, args.c, ''), ('D', 12, args.d, '唱片'), ('E', 12, args.e, '终验')]
    for letter, count, folder, part in groups:
        ref = args.data / part
        observed = read_csv(ref / 'events.csv')
        rows = [r for r in read_csv(ref / 'census.csv')
                if r['depth'] == '16' and r['method'] == 'four']
        index = {r['file']: r for r in rows}
        files = sorted(p for p in folder.iterdir() if p.suffix.lower() in ('.wav', '.flac', '.mp3'))
        sources = {p.stem: p for p in files}
        c.check(len(rows) == len(index) == len(observed) == len(sources) == len(files) == count
                and set(sources) == set(index) == {r['file'] for r in observed}
                and all(k.startswith(letter) for k in index), (letter, 'manifest'))
        for r in observed:
            k = r['file']
            yield sources[k], r, index[k], args.engine.resolve(), args.dll.resolve()


def selections(x, y):
    """Cross-check the census windows using a second run-length calculation."""
    counts, windows = c.events(x, y)
    active = np.flatnonzero(np.any(x != y, axis=1))
    cuts = np.flatnonzero(np.diff(active) > 1) + 1
    span = int(active[-1] - active[0] + 1) if len(active) else 0
    starts = active[np.r_[0, cuts]] if len(active) else []
    ends = active[np.r_[cuts - 1, -1]] + 1 if len(active) else []
    expected = [[int(a), int(b)] for a, b in zip(starts, ends)
                if 4 <= b-a <= 7 and b >= 4104 and b+48000 <= len(x)]
    c.check(windows == expected, 'window set')
    return counts, windows, len(active), span


def old_cache(render, src, windows, bits):
    """Build checkpoints in time order. No reset anywhere after frame 0."""
    old, terminal = render(src, 0, bits)
    states = np.empty((len(windows), 2, 4), dtype='<i8')
    state, previous = ZERO, 0
    for i, (a, b) in enumerate(windows):
        for j, stop in enumerate((a, b)):
            block, state = render(src[previous:stop], previous, bits, state)
            c.check(np.array_equal(block, old[previous:stop]), (bits, previous, 'old cache'))
            states[i, j] = state
            previous = stop
    tail, state = render(src[previous:], previous, bits, state)
    c.check(np.array_equal(tail, old[previous:]) and state == terminal, (bits, 'old suffix'))
    return old, states, terminal


def metrics(d, ch):
    v = np.abs(d[:, ch])
    return int(v @ v), int(v.max()), int(np.count_nonzero(v))


def unpack(data, windows):
    c.check(len(data) == len(windows)*RECORD.size, 'mask record count')
    tape = {}
    for pair, (a, b, *words) in zip(windows, RECORD.iter_unpack(data)):
        c.check([a, b] == pair and all(0 <= w < 2**24 for w in words), 'mask format')
        for j, w in enumerate(words):
            if w:
                tape[2*(b-4)+j] = w
    return tape


def process(src, dst, windows, eng, solver, row):
    gains = np.full(len(src), c.GAIN, dtype='<i4')

    def render(samples, origin, bits, state=ZERO, mask=None):
        return eng.run(samples, gains[:len(samples)], bits, origin, state, mask, hi=True)

    edited = src.copy()
    outside = np.ones(len(src), dtype=bool)
    for a, b in windows:
        edited[a:b] = dst[a:b]
        outside[a:b] = False
    n = sum(b-a for a, b in windows)
    c.check(n == np.count_nonzero(np.any(edited != src, axis=1)), 'edited frames')
    old, checkpoint, end = {}, {}, {}
    cache, masks = {}, {m: bytearray() for m in METHODS}
    row.update(events=len(windows), selected_frames=n, gap_frames=len(src)-n,
               gaps=len(windows)+1, edited_sha=digest(edited), checkpoint_bytes=0,
               full_bytes=0, write_bytes=0, mask_record_bytes=RECORD.size*len(windows),
               channel_depth_tests=0, sse_better=0, peak_better=0, changes_better=0,
               better_events=0, state_checks=0, inverse_checks=0)
    for bits in c.DEPTHS:
        old[bits], checkpoint[bits], end[bits] = old_cache(render, src, windows, bits)
        row['checkpoint_bytes'] += checkpoint[bits].nbytes
        row['full_bytes'] += old[bits].nbytes
        for m in METHODS:
            cache[m, bits] = old[bits].copy()
            row.update({f'{m}_{k}{bits}': 0 for k in ('sse', 'peak', 'changes')})

    for i, (a, b) in enumerate(windows):
        t = b-4
        entries, normal, plain = {}, {}, {}
        for bits in c.DEPTHS:
            state = checkpoint[bits][i, 0]
            if a < t:
                _, state = render(dst[a:t], a, bits, state)
            entries[bits] = state
            normal[bits], plain[bits] = render(dst[a:b], a, bits, checkpoint[bits][i, 0])
        r, s = checkpoint[16][i, 1], plain[16]
        products = dst[t:b].astype('<i8') * c.GAIN
        plans = {'fixed': plan4(4, t, r, s), 'safe': solver.plan(t, r, s, products, entries)}
        words = tuple(digit(t, j//2, j%2) for j in range(8))
        goals = [(u, v+(a-t)*u) for u, v in c.targets(src[a:b], dst[a:b])]
        restored = solver.inverse(t, r, s, products, entries, plans['safe'])
        for ch, (u, v) in enumerate(goals):
            fixed = tuple(words[j] ^ plans['fixed'].get(j, 0) for j in range(ch, 8, 2))
            c.check(transfer(fixed, u % c.WORD, v % c.WORD, reverse=True)
                    == words[ch::2] == restored[ch], (a, ch, 'inverse'))
            row['inverse_checks'] += 2
        d = {}
        for m, plan in plans.items():
            c.check(all(0 <= j < 8 and 0 < w < 2**24 for j, w in plan.items()), (a, m, 'mask'))
            masks[m].extend(RECORD.pack(a, b, *(plan.get(j, 0) for j in range(8))))
            local = {2*(t-a)+j: w for j, w in plan.items()}
            for bits in c.DEPTHS:
                q = 1 << (40-bits)
                peak = c.check_words(words, plan, q, goals, (a, m, bits))
                c.check(5*peak <= 2*(q-1), (a, m, bits, 'word bound'))
                start, finish = checkpoint[bits][i]
                result, state = render(dst[a:b], a, bits, start, local)
                c.check(np.array_equal(state, finish), (a, m, bits, 'state'))
                row['state_checks'] += 1
                cache[m, bits][a:b] = result
                if m == 'safe':
                    row['write_bytes'] += result.nbytes
                diff = result.astype('<i8') - normal[bits]
                c.check(not np.any(diff[:t-a]), (a, m, bits, 'outside last four'))
                d[m, bits] = diff
                row[f'{m}_sse{bits}'] += int((diff*diff).sum())
                key = f'{m}_peak{bits}'
                row[key] = max(row[key], int(np.abs(diff).max()))
                row[f'{m}_changes{bits}'] += int(np.count_nonzero(diff))
        better = False
        for bits in c.DEPTHS:
            for ch in (0, 1):
                ref, got = (metrics(d[m, bits], ch) for m in METHODS)
                row['channel_depth_tests'] += 1
                for k, x, y in zip(('sse', 'peak', 'changes'), ref, got):
                    c.check(y <= x, (a, bits, ch, k, x, y))
                    if y < x:
                        better = True
                        row[k+'_better'] += 1
        row['better_events'] += int(better)

    for bits in c.DEPTHS:
        plain, _ = render(edited, 0, bits)
        row[f'plain_gap_diff{bits}'] = int(np.count_nonzero(plain[outside] != old[bits][outside]))
    for m in METHODS:
        tape = unpack(masks[m], windows)
        row[m+'_mask_sha'] = digest(masks[m])
        row[m+'_nonzero_words'] = len(tape)
        for bits in c.DEPTHS:
            whole, last = render(edited, 0, bits, ZERO, tape)
            patch = cache[m, bits]
            gap = int(np.count_nonzero(whole[outside] != old[bits][outside]))
            mismatch = int(np.count_nonzero(whole != patch))
            c.check(gap == mismatch == 0 and last == end[bits], (m, bits, 'whole'))
            row[f'{m}_gap_diff{bits}'] = gap
            row[f'{m}_patch_diff{bits}'] = mismatch
            row[f'{m}_vs_old{bits}'] = int(np.count_nonzero(whole != old[bits]))
            row[f'{m}_whole_sha{bits}'] = digest(whole)
            row[f'{m}_patch_sha{bits}'] = digest(patch)
    c.check(row['write_bytes'] == 24*n and row['channel_depth_tests'] == 6*len(windows)
            and row['state_checks'] == 6*len(windows)
            and row['inverse_checks'] == 4*len(windows), 'accounting')
    return row


def run(task):
    path, manifest, ref, library, dll = task
    x, y, size, clips = c.decode(path)
    counts, windows, active, span = selections(x, y)
    counts.update(frames=len(x), ff_frames=size, clips=clips, src_sha=digest(x), ff_sha=digest(y))
    for k, v in counts.items():
        c.check(str(v) == manifest[k], (path.name, k))
    coords = digest(b''.join(COORD.pack(a, b) for a, b in windows))
    c.check(len(x) == 288000 and len(windows) == int(ref['events'])
            and coords == ref['intervals_sha'], (path.name, 'timeline'))
    row = dict(file=path.stem, **counts, intervals_sha=coords, all_diff_frames=active, all_diff_span=span)
    return process(x, y, windows, Engine(library), Cascade(dll, off=13, flags=3), row)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('engine', 'dll', 'c', 'd', 'e', 'out'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--data', type=Path, default=HERE.parent / '数据')
    parser.add_argument('--jobs', type=int, choices=(1, 2, 3), default=1)
    args = parser.parse_args()
    c.check((c.GAIN, c.PRE, c.WIN, c.POST, c.DEPTHS) == (57345, 4096, 8, 48000, (16, 20, 24)),
            'settings')
    c.check(args.out.suffix.lower() == '.csv' and not args.out.exists(), 'choose a new CSV')
    tasks = list(inputs(args))
    rows = []
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        for row in pool.map(run, tasks):
            rows.append(row)
            print(row['file'], row['events'], row['better_events'], flush=True)
    with NamedTemporaryFile(mode='w', newline='', encoding='utf-8',
                            dir=args.out.parent, delete=False) as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    Path(f.name).rename(args.out)
    print('files', len(rows), 'events', sum(r['events'] for r in rows), 'sha256', digest(args.out.read_bytes()))


if __name__ == '__main__':
    main()
