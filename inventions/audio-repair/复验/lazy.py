"""Exact R10.1 lazy forward and paired mask-generation benchmark.

Windows x64, from 复验 (MinGW-w64 g++, Python 3.12, NumPy and FFmpeg):
    g++ -std=c++17 -O3 -static -shared oracle.cpp -o engine2.dll
    g++ -std=c++17 -O3 -static -shared cascade.cpp -o cascade.dll
    g++ -std=c++17 -O3 -static -shared lazy.cpp -o lazy.dll
    py -3.12 -B lazy.py engine2.dll cascade.dll lazy.dll --e ../../终验/audio --c ../../新样本/audio --d ../../外验/audio --out lazy_rerun.csv

In the existing R10.1 Python project with its certified pairs.bin, create
Lazy('lazy.dll') and call plan() as for Cascade('cascade.dll'). The
benchmark also needs the original audio and the files events.csv, census.csv
and safe_all.csv in ../数据/终验 (E), ../数据 (C) and ../数据/唱片 (D). Omit
--c or --d to skip that group. Use --data to set the root of the CSV tree.
These isolated events do not use the states of the continuous campaign.

Each row records one event. Timings are wall-clock nanoseconds for the
Python plan() call including both channels. Each method gets one untimed
warm-up before the first event of each group. Call order alternates by
event and by round. The 'first' field identifies the method
called first in round 1. The fields cascade_ns and lazy_ns contain the
within-event medians. Numbered fields contain every raw time. The timer
excludes loading, decoding, context generation, mask checks, inversion and
CSV I/O. The timings concern plan() alone, not the entire audio edit.

The words_equal field counts matching uint32 words in the two plans.
The mask_sha field gives the digest of the eight little-endian words.
The inverse_channels field counts channels recovered by the full inverse.
A mismatch stops the run before it publishes the CSV. The group medians
give each event equal weight.
"""
import argparse
import csv
import ctypes as ct
from hashlib import sha256
from operator import index
from pathlib import Path
from statistics import median
from struct import pack
from tempfile import NamedTemporaryFile
from time import perf_counter_ns

from adapt import _I, _P, _U8, _aux, _vec
from cascade import Cascade
from core import S, digit


class Lazy(Cascade):
    """R10.1 only. Inverse and certificate requests run the full Cascade."""
    def __init__(self, dll, off=13, flags=3):
        if index(off) != 13 or index(flags) != 3:
            raise ValueError('Lazy requires off=13, flags=3')
        path = Path(dll).resolve(strict=True)
        super().__init__(path, 13, 3)
        self.forward = ct.CDLL(str(path)).lazy4
        self.forward.argtypes = ([ct.c_int]*7 + [_P]*3 +
                                 [ct.POINTER(_U8), ct.POINTER(ct.c_int)])
        self.forward.restype = ct.c_int

    def transfer(self, a, r, t, c, context, reverse=False, certificate=False):
        if self.off != 13 or self.flags != 3:
            raise ValueError('Lazy requires off=13, flags=3')
        if reverse or certificate:
            return super().transfer(a, r, t, c, context, reverse, certificate)
        origin, products, entries, mode = context
        if c not in (0, 1) or mode != 'pcm':
            raise ValueError('channel or mode')
        x = _vec(a, 4, 0, S)
        raw = (_I*4)(*_aux(origin, c))
        xg = (_I*4)(*(z[c] for z in products))
        entry = (_I*6)(*(v for b in (24, 20, 16) for v in entries[b][2*c:2*c+2]))
        zero = sum(x) % S
        first = (x[1] + 2*x[2] + 3*x[3]) % S
        m = 0x333 << 13
        rank = 0
        for j in (0, 4, 8):
            k = 13 + j
            rank |= (4*((x[2] >> k) & 3) + ((x[3] >> k) & 3)) << j
        out = (ct.c_int*4)()
        status = self.forward(index(r) % S, index(t) % S, zero, first,
                              x[2] & ~m, x[3] & ~m, rank, raw, xg, entry,
                              self.anchor, out)
        if status:
            raise ArithmeticError(('lazy4', status))
        return tuple(out)


def event_inputs(engine, audio, data, group):
    """Recover exactly the isolated 4104-frame context used by quality.py."""
    import numpy as np
    import census as c

    def read(filename):
        with (data / filename).open(encoding='utf-8-sig', newline='') as f:
            return list(csv.DictReader(f))

    def unique(rows, key):
        d = {key(r): r for r in rows}
        c.check(len(d) == len(rows), 'duplicate manifest key')
        return d

    refs = unique(read('events.csv'), lambda r: r['file'])
    census = unique([r for r in read('census.csv')
                     if r['method'] == 'four' and r['depth'] == '16'], lambda r: r['file'])
    masks = unique(read('safe_all.csv'),
                   lambda r: (r['file'], int(r['start']), int(r['n'])))
    c.check(set(refs) == set(census) and len(refs) == (24 if group == 'C' else 12)
            and all(f.startswith(group) for f in refs), (group, 'manifest'))
    gains = np.full(c.CUT, c.GAIN, dtype='<i4')
    for name, ref in refs.items():
        files = list(audio.glob(name + '.*'))
        c.check(len(files) == 1, (name, 'audio'))
        x, y, _, _ = c.decode(files[0])
        c.check(sha256(x.tobytes()).hexdigest() == ref['src_sha'] and
                sha256(y.tobytes()).hexdigest() == ref['ff_sha'], (name, 'decode'))
        _, windows = c.events(x, y)
        intervals = b''.join(pack('<II', a, b) for a, b in windows)
        c.check(len(windows) == int(census[name]['events']) == int(ref['exact_eligible'])
                and sha256(intervals).hexdigest() == census[name]['intervals_sha'],
                (name, 'events'))
        for start, stop in windows:
            pos, origin = stop - 4, stop - c.CUT
            old = x[origin:stop]
            new = old.copy()
            new[start-origin:] = y[start:stop]
            product = y[pos:stop].astype('i8') * c.GAIN
            entries = {}
            for bits in c.DEPTHS:
                _, entries[bits] = engine.run(new[:-4], gains[:-4], bits, origin, hi=True)
            _, terminal = engine.run(old, gains, 16, origin, hi=True)
            _, plain = engine.run(y[pos:stop], gains[-4:], 16, pos, entries[16], hi=True)
            key = name, start, stop - start
            yield key, (pos, terminal, plain, product, entries), masks.pop(key)['mask_sha']
        print(name, len(windows), flush=True)
    c.check(not masks, (group, 'unused mask references'))


def words(mask):
    return pack('<8I', *(mask.get(i, 0) for i in range(8)))

def measure(engine, methods, audio, data, group, rounds):
    from census import check
    rows = []
    for seq, (key, args, expected) in enumerate(event_inputs(engine, audio, data, group)):
        if seq == 0:
            for method in methods:
                check(sha256(words(method.plan(*args))).hexdigest() == expected, (key, 'warmup'))
        name, start, n = key
        first = seq & 1
        row = dict(group=group, file=name, start=start, n=n, rounds=rounds,
                   first=('cascade', 'lazy')[first])
        times = ([], [])
        plans = [None, None]
        for j in range(rounds):
            k = (first + j) & 1
            for i in (k, 1-k):
                method = methods[i]
                tick = perf_counter_ns()
                plan = method.plan(*args)
                elapsed = perf_counter_ns() - tick
                times[i].append(elapsed)
                plans[i] = plan
            original, fast = plans
            check(original == fast and words(original) == words(fast), (key, j, 'plan'))
            digest = sha256(words(fast)).hexdigest()
            check(digest == expected, (key, j, 'mask_sha'))
        inv = methods[1].inverse(*args, fast)
        target = [tuple(digit(args[0], i, c) for i in range(4)) for c in (0, 1)]
        check(inv == target, (key, 'inverse'))
        row.update(cascade_ns=median(times[0]), lazy_ns=median(times[1]),
                   words_equal=8, inverse_channels=len(inv), mask_sha=digest)
        for j in range(rounds):
            row['cascade_ns_' + str(j+1)] = times[0][j]
            row['lazy_ns_' + str(j+1)] = times[1][j]
        rows.append(row)
    return rows


def summary(label, rows):
    a, b = ([r[key] for r in rows] for key in ('cascade_ns', 'lazy_ns'))
    print(f'{label}: {len(rows)} events; median plan time (ms) '
          f'{median(a)/1e6:.6f} -> {median(b)/1e6:.6f}; '
          f'reduction at medians {1-median(b)/median(a):.3%}; '
          f'median paired reduction {median(1-y/x for x, y in zip(a, b)):.3%}; '
          f'reduction in summed medians {1-sum(b)/sum(a):.3%}', flush=True)


def main():
    import os
    from engine import Engine

    parser = argparse.ArgumentParser(description='Paired forward plan() benchmark')
    for name in ('engine', 'cascade', 'lazy'):
        parser.add_argument(name, type=Path)
    for group in ('e', 'c', 'd'):
        parser.add_argument('--'+group, type=Path, required=(group == 'e'),
                            help='audio folder for group ' + group.upper())
    parser.add_argument('--data', type=Path,
                        default=Path(__file__).resolve().parents[1] / '数据')
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--rounds', type=int, default=3)
    args = parser.parse_args()
    if args.rounds < 1 or args.rounds % 2 == 0:
        parser.error('--rounds must be a positive odd integer')
    if args.out.exists():
        raise FileExistsError(args.out)
    for p in (args.engine, args.cascade, args.lazy):
        print(p.name, sha256(p.read_bytes()).hexdigest(), flush=True)
    renderer = Engine(args.engine)
    methods = (Cascade(args.cascade.resolve(strict=True)), Lazy(args.lazy))
    all_rows = []
    for group, audio, sub in (('E', args.e, '终验'), ('C', args.c, ''), ('D', args.d, '唱片')):
        if audio is not None:
            rows = measure(renderer, methods, audio, args.data / sub, group, args.rounds)
            summary(group, rows)
            all_rows.extend(rows)
    summary('All', all_rows)
    tmp = NamedTemporaryFile(mode='w', newline='', encoding='utf-8',
                             dir=args.out.parent, delete=False)
    try:
        with tmp as f:
            writer = csv.DictWriter(f, fieldnames=list(all_rows[0]))
            writer.writeheader()
            writer.writerows(all_rows)
        # Publish atomically and never replace a previous result (NTFS).
        os.link(tmp.name, args.out)
    finally:
        Path(tmp.name).unlink(missing_ok=True)
    print(args.out.name, sha256(args.out.read_bytes()).hexdigest(), flush=True)


if __name__ == '__main__':
    main()
