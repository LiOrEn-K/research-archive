"""Three-output hot-cache timing on the 24 original-length stereo PCM files.

Run from the directory containing this file (Windows x64, Python 3.12 with
NumPy, FFmpeg and MinGW-w64 g++ on PATH). PCM is the directory produced
by prepare.py. The --data folder must contain inventory.json and new.csv.

    py -3.12 -B cost.py PCM result.csv --data ../数据 --work build

Without --dll, this builds oracle.cpp, rapid.cpp and cascade.cpp from the
files here. To test existing binaries give --dll engine2.dll rapid.dll
cascade.dll (absolute paths or paths relative to the current directory).
All compilations use a fresh directory under --work. Original data and
binaries remain unchanged. --only C01_supermarket --rounds 3 is a smoke test.

The standard-library summary command reads saved timings only:
    py -3.12 -B cost.py --summary ../数据/cost.csv

phase=e2e: one complete in-memory edit produces 16/20/24-bit output views.
Cached input, edited gain, old PCM, entry and old splice states and the
expanded table are available. The five mask methods render the edit, compute
the mask and rerender the affected frames. Each checks natural closure
and returns a head and a borrowed suffix pointer for each depth. Method
reset explicitly overwrites the state after ordinary local rendering.
Method rerender writes the entire remaining audio normally.

The native timer excludes reading, FFmpeg gain extraction, initial cache
building and output buffer allocation. It also excludes Python dispatch,
reference checks, suffix copying and file export.

phase=horizon reruns the same ordinary
operation with a shorter suffix, skipping horizons at least as long as the
file remainder. A zero suffix needs no splice. The summary compares each
truncation with the local timing on the same file, not a second local run.

phase=e2e_stream: repeat the full edit after reading a separate 192 MiB
arena (one byte per 64 B). This perturbs cache residency but cannot ensure
eviction. Stream trials run in a separate randomized block after regular
trials for each file. The scan itself is outside the timer.

phase=mask: mask generation alone given states. Phase solver replays six
assign4 or two safe4 calls on the actual inputs with no mask selection.
The diagnostic timings are not additive. The repeats column counts calls
per sample. raw_ns records each sample's duration per call in nanoseconds.
The summary uses microseconds, first taking medians within files and then
across files. Speed ratios are medians of the paired per-file ratios.
load_ms is one process-first anchors() call shared by all rows, not a
per-edit cost or a controlled cold-disk measurement. No timer subtraction.
"""
import argparse
import ast
import csv
import ctypes as ct
from hashlib import sha256
import json
from pathlib import Path
import random
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True


def packed_json(z):
    return json.dumps(z, separators=(',', ':'))


def summarize(t):
    q = statistics.quantiles(t, n=10, method='inclusive')
    mid = statistics.median(t)
    mad = statistics.median([abs(v-mid) for v in t])
    return dict(median_us=mid/1000, mad_us=mad/1000, p10_us=q[0]/1000,
                p90_us=q[-1]/1000, raw_ns=packed_json(t))


def report(path):
    """Check the saved timings and reduce within files before across files."""
    def check(ok):
        if not ok:
            raise ValueError('inconsistent timing, edit or reuse data')

    with Path(path).open(encoding='utf8', newline='') as f:
        rows = list(csv.DictReader(f))
    check(bool(rows))
    mids = {}
    orders = {}
    files = set()
    for row in rows:
        name, phase, method = row['file'], row['phase'], row['method']
        files.add(name)
        tail_count = int(row['tail_frames'])
        key = phase, method, tail_count if phase == 'horizon' else None
        t = json.loads(row['raw_ns'])
        order = json.loads(row['order'])
        check(len(order) == len(t) == int(row['rounds']) >= 3 and min(t) > 0)
        block = (name, phase == 'e2e_stream')
        orders.setdefault(block, []).append(order)
        summary = summarize(t)
        for k in ('median_us', 'mad_us', 'p10_us', 'p90_us'):
            check(summary[k] == float(row[k]))
        check(name not in mids.setdefault(key, {}))
        mids[key][name] = summary
        remaining = int(row['frame_count']) - int(row['start']) - int(row['n'])
        check(0 <= tail_count <= remaining and (phase == 'horizon' or tail_count == remaining))
        if phase.startswith('e2e'):
            reuse = 0 if method == 'rerender' else remaining
            check(int(row['reused_frames']) == reuse)
            check(int(row['head_frames']) + reuse == remaining + int(row['n']))
            check(int(row['naturally_closed']) == int(method not in ('reset', 'rerender')))
            check(int(row['state_overwritten']) == int(method == 'reset'))
            for bits in ('16', '20', '24'):
                changed = int(row['ordinary_tail_changes'+bits])
                check(changed > 0 and int(row['tail_vs_cache'+bits]) ==
                      (0 if reuse else changed))
    for block in orders.values():
        for perm in zip(*block, strict=True):
            check(sorted(perm) == list(range(len(perm))))
    median = statistics.median
    result = dict(files=len(files), load_ms=float(rows[0]['load_ms']),
                  clock_ns=float(rows[0]['clock_ns']))
    for key, group in mids.items():
        phase, method, n = key
        if phase != 'horizon':
            check(set(group) == files)
        label = str(n/48000) if phase == 'horizon' else method
        med = {f: v['median_us'] for f, v in group.items()}
        item = dict(n=len(group), median_us=median(med.values()),
                    median_mad_us=median(v['mad_us'] for v in group.values()),
                    median_p10_us=median(v['p10_us'] for v in group.values()),
                    median_p90_us=median(v['p90_us'] for v in group.values()))
        if phase.startswith('e2e'):
            base = mids[phase, 'rerender', None]
            ratios = [base[f]['median_us']/v for f, v in med.items()]
            item.update(median_rerender_over_method=median(ratios),
                        faster=sum(x > 1 for x in ratios),
                        slower_files=sorted(f for f, v in med.items()
                                            if v > base[f]['median_us']))
        if phase == 'horizon':
            # Local operations reference the suffix only by pointer and length.
            # Only the ordinary render needs explicit timing at each horizon.
            for m in ('four', 'rapid', 'cascade'):
                item[m+'_faster'] = sum(mids['e2e', m, None][f]['median_us'] < v
                                        for f, v in med.items())
        result.setdefault(phase, {})[label] = item
    return result


if __name__ == '__main__' and sys.argv[1:2] == ['--summary']:
    if len(sys.argv) != 3:
        raise SystemExit('usage: cost.py --summary cost.csv')
    print(json.dumps(report(sys.argv[2]), indent=2))
    raise SystemExit(0)


import numpy as np
from adapt import Opt
from bench import sample, ensure, peak
from cascade import Cascade
from core import DEPTHS, G0, digit
from engine import Engine
from guard import anchors
from study import controls

HERE = Path(__file__).resolve().parent
METHODS = ('packed', 'pair', 'four', 'rapid', 'cascade', 'reset', 'rerender')
WIDTH = (8, 2, 4, 4, 4, 0, 0)
SEED = 12151145
HORIZONS = (0, 48, 480, 4800, 12000, 24000, 36000, 48000, 60000, 96000,
            192000, 288000, 331200, 384000, 480000, 576000)
ARENA = 192 << 20


P = ct.c_void_p


class Job(ct.Structure):
    _fields_ = [(k, P) for k in ('render', 'rapid', 'cascade', 'table',
                                 'x', 'g', 'entry', 'target')] + [
        ('base', P*3), ('out', P*3), ('state', P), ('tape', P), ('suffix', P*3)
    ] + [(k, ct.c_int) for k in ('start', 'n', 'remaining', 'head', 'reused')]


def compile_native(args):
    args.work.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix='native_', dir=args.work)).resolve()
    print('build:', tmp, flush=True)
    shutil.copyfile(HERE/'cost.cpp', tmp/'cost.cpp')

    def build(name):
        cmd = ['g++', '-std=c++17', '-O3', '-static', '-shared',
               name+'.cpp', '-o', name+'.dll']
        subprocess.run(cmd, cwd=tmp, check=True)
        return tmp/(name+'.dll')

    if args.dll is None:
        for name in ('oracle.cpp', 'rapid.cpp', 'guard.cpp', 'cascade.cpp'):
            shutil.copyfile(HERE/name, tmp/name)
        dll = list(map(build, ('oracle', 'rapid', 'cascade')))
    else:
        dll = [p.resolve(strict=True) for p in args.dll]
    timer = build('cost')
    for path in [*dll, timer]:
        print(path.name, sha256(path.read_bytes()).hexdigest(), flush=True)
    native = ct.CDLL(str(timer))
    native.measure.argtypes = [ct.POINTER(Job)] + [ct.c_int]*3 + [ct.POINTER(ct.c_double)]
    native.measure.restype = ct.c_int
    native.overhead.argtypes = []
    native.overhead.restype = ct.c_double
    native.job_size.argtypes = []
    native.job_size.restype = ct.c_size_t
    native.sweep.argtypes = [P, ct.c_size_t]
    native.sweep.restype = ct.c_uint64
    ensure(native.job_size() == ct.sizeof(Job), 'ABI size')
    return native, dll


def sha(a):
    return sha256(memoryview(a).cast('B')).hexdigest()


def dataset(args):
    manifest = json.loads((args.data/'inventory.json').read_text('utf8'))
    ensure(len(manifest) == len(set(z['name'] for z in manifest)) == 24, 'manifest')
    with (args.data/'new.csv').open(encoding='utf8', newline='') as f:
        records = list(csv.DictReader(f))
    cases = []
    for i, info in enumerate(manifest):
        name = info['name']
        if args.only and name not in args.only:
            continue
        # C08 has no edited samples at 2/5. Its existing 1/5 edit is used.
        case = 0 if name == 'C08_reading' else 1
        windows = [r for r in records if r['file'] == name]
        if case == 0:
            ensure(any(r['case'] == '1' and r['status'] == 'no_edit'
                       for r in windows), 'C08 selection changed')
        edits = {(r['method'], int(r['depth'])): r for r in windows
                 if int(r['case']) == case and r['status'] == 'ok'}
        ensure(len(edits) == 18, ('edit selection', name))
        cases.append((i, info, case, edits))
    ensure(not args.only or len(cases) == len(set(args.only)), 'unknown file')
    random.Random(SEED).shuffle(cases)
    return cases


def setup_input(args, info, case, edit):
    x = np.fromfile(args.pcm/(info['name']+'.pcm'), '<i2').reshape(-1, 2)
    ensure(len(x) == info['frames'] and sha(x) == info['pcm_sha'], 'PCM identity')
    start, n = len(x)*(case+1)//5, (1024, 2048)[case]
    stop = start+n
    ensure(start >= 24000 and stop+331200 < len(x) < 10**9, 'bounds')
    ensure(start == int(edit['start']) and n == int(edit['n'])
           and sha(x[start:stop]) == edit['old_sha'] == edit['new_sha'], 'edit window')
    g = np.full(len(x), G0, dtype='<i4')
    h = g.copy()
    h[start:stop] = sample(x, start, n)
    ensure(sha(h[start:stop]) == edit['levels_sha'] and np.any(h[start:stop] != G0),
           'gain identity or no edit')
    return x, g, h, start, n


def trials(remaining):
    # Full edit, shorter ordinary jobs and diagnostic microbenchmarks.
    for op in range(7):
        yield 'e2e', op, remaining, 1
    for count in HORIZONS:
        if count < remaining:
            yield 'horizon', 6, count, 1
    for op, reps in enumerate((4096, 32768, 4096, 4, 1)):
        yield 'mask', op, remaining, reps
        if op in (3, 4):
            yield 'solver', op, remaining, reps


def one(args, native, engine, opt, casc, arena, record):
    i, info, case, edits = record
    ref = edits['four', 16]
    name = info['name']
    x, g, h, start, n = setup_input(args, info, case, ref)
    stop = start+n
    rem = len(x)-stop
    begin4 = stop-4
    meta = dict(file=name, case=case, frame_count=len(x), start=start, n=n,
                gain_changes=int(np.count_nonzero(h[start:stop] != G0)),
                levels_sha=ref['levels_sha'], pcm_sha=info['pcm_sha'])

    # Build old outputs and exact edit checkpoints from file start. Independently
    # render the ordinary file for comparison, and capture entries for the
    # Python reference mask calls. The native edit never receives those entries.
    base, last, ordinary, final, entry4, plain = {}, {}, {}, {}, {}, {}
    entry = np.empty((3, 4), dtype='<i8')
    target = np.empty_like(entry)
    state = np.empty_like(entry)
    out = np.empty((3, len(x)-start, 2), dtype='<i4')
    tape = np.empty(16, dtype='<u4')
    for d, b in enumerate(DEPTHS):
        base[b], last[b] = engine.run(x, g, b, 0)
        ordinary[b], final[b] = engine.run(x, h, b, 0)
        _, entry[d] = engine.run(x[:start], g[:start], b, 0)
        _, target[d] = engine.run(x[start:stop], g[start:stop], b, start, entry[d])
        _, entry4[b] = engine.run(x[start:begin4], h[start:begin4], b, start, entry[d])
        _, plain[b] = engine.run(x[begin4:stop], h[begin4:stop], b, begin4, entry4[b])
        ensure(np.array_equal(base[b][:start], ordinary[b][:start]), 'prefix')
        ensure(plain[b] != target[d].tolist(), 'ordinary unexpectedly closed')
        diff = np.count_nonzero(base[b][stop:] != ordinary[b][stop:])
        ensure(diff > 0, 'no actual ordinary suffix change')
        meta['ordinary_tail_changes'+str(b)] = int(diff)
        if case == 1:
            old = edits['four', b]
            ensure(int(old['from_zero']) and int(old['tail']) == rem and
                   int(old['plain_tail']) == diff and
                   ast.literal_eval(old['old_end']) == target[d].tolist() and
                   ast.literal_eval(old['ordinary_end']) == plain[b], 'full reference')
    refplans = controls(n, start, target[0], plain[16])
    xg = x[begin4:stop].astype('<i8')*h[begin4:stop, None]
    contexts = begin4, target[0], plain[16], xg, entry4
    for method, planner in (('rapid', opt), ('cascade', casc)):
        p = planner.plan(*contexts)
        recovered = planner.inverse(*contexts, p)
        ensure([tuple(map(int, row)) for row in recovered] ==
               [tuple(digit(begin4, k, c) for k in range(4)) for c in range(2)],
               ('inverse', method))
        refplans[method] = {2*(n-4)+k: v for k, v in p.items()}
    refplans.update(reset={}, rerender={})
    for label in ('packed', 'pair', 'four'):
        ensure(refplans[label] == dict(json.loads(edits[label, 16]['mask'])),
               ('existing mask', label))

    job = Job(ct.cast(engine.lib.render, P), ct.cast(opt.lib.assign4, P), ct.cast(casc.f, P),
              ct.addressof(casc.anchor), x[start:].ctypes.data, h[start:].ctypes.data,
              entry.ctypes.data, target.ctypes.data,
              (P*3)(*(base[b][start:].ctypes.data for b in DEPTHS)),
              (P*3)(*(v.ctypes.data for v in out)), state.ctypes.data, tape.ctypes.data,
              (P*3)(), start, n, rem, 0, 0)

    def execute(trial):
        phase, op, tail, reps = trial
        code = {'mask': 1, 'solver': 2}.get(phase, 0)
        job.remaining = tail
        elapsed = ct.c_double()
        if phase == 'e2e_stream':
            ensure(native.sweep(arena.ctypes.data, arena.nbytes) == (ARENA//64)*37, 'sweep')
        status = native.measure(ct.byref(job), op, code, reps, ct.byref(elapsed))
        ensure(status == 0 and elapsed.value > 0, ('native', trial, status))
        if code == 0:
            if op == 6 and tail == rem:
                ensure(state.tolist() == [final[b] for b in DEPTHS], 'ordinary final state')
            reuse = 0 if op == 6 else tail
            ensure(job.head == n+tail-reuse and job.reused == reuse,
                   ('segment lengths', trial))
            for d, b in enumerate(DEPTHS):
                ensure(job.suffix[d] == (base[b][stop:].ctypes.data if reuse else None),
                       'suffix is not the cached array')
            if op != 6:
                ensure(np.array_equal(state, target), 'state or reset')
        if op < 5:
            m = WIDTH[op]
            plan = {2*(n-m)+k: int(v) for k, v in enumerate(tape[:2*m]) if v}
            ensure(plan == refplans[METHODS[op]], ('plan mismatch', trial))
        return elapsed.value

    def check_complete(op):
        # Poison the destination so a previous run cannot conceal missing writes.
        out.fill(0x7fffffff)
        state.fill(0x7fffffff)
        execute(('e2e', op, rem, 1))
        method = METHODS[op]
        p = refplans[method]
        detail = dict(head_frames=job.head, reused_frames=job.reused,
                      naturally_closed=int(op < 5), state_overwritten=int(op == 5),
                      mask=packed_json(sorted(p.items())))
        for d, b in enumerate(DEPTHS):
            ordinary_edit = ordinary[b][start:stop]
            delta = out[d, :n].astype('<i8')-ordinary_edit
            y = base[b]
            if op < 5:
                continuous, end = engine.run(x, h, b, 0, plan={2*start+k: v for k, v in p.items()})
                ensure(np.array_equal(continuous[:start], y[:start]) and
                       np.array_equal(continuous[start:stop], out[d, :n]) and
                       np.array_equal(continuous[stop:], y[stop:]) and end == last[b],
                       ('continuous output', name, method, b))
                ensure(not delta[:-WIDTH[op]].any(), 'outside support')
                if case == 1 and method == 'four':
                    ensure(sha(continuous) == edits['four', b]['continuous_sha'], 'file digest')
                q = 1 << (40-b)
                pk = peak(p, start, q)
                if op == 0:
                    ensure(pk*2 <= q, 'packed bound')
                if op in (2, 3, 4):
                    ensure(pk*5 <= 2*(q-1), 'four-frame bound')
                detail['word_peak'+str(b)] = pk
                del continuous
            elif op == 5:
                # Reset is not a mask: compare with an explicit state replacement.
                tail, end = engine.run(x[stop:], h[stop:], b, stop, state[d])
                ensure(not delta.any() and np.array_equal(tail, y[stop:]) and end == last[b],
                       ('explicit reset', b))
                del tail
            else:
                ensure(np.array_equal(out[d], ordinary[b][start:]) and
                       state[d].tolist() == final[b], ('ordinary', b))
            detail['sse'+str(b)] = int(np.sum(delta*delta))
            detail['changes'+str(b)] = int(np.count_nonzero(delta))
            detail['peak_code'+str(b)] = int(np.max(abs(delta)))
            detail['tail_vs_cache'+str(b)] = (0 if op != 6 else meta['ordinary_tail_changes'+str(b)])
        return detail

    checks = [check_complete(op) for op in range(7)]
    for b in DEPTHS:
        for field in ('sse', 'changes', 'peak_code'):
            k = field+str(b)
            ensure(checks[4][k] <= checks[2][k], ('cascade limits', k))
    jobs = list(trials(rem))
    log = {t: [] for t in jobs}
    positions = {t: [] for t in jobs}
    rnd = random.Random(SEED+i)
    # Validate the additional ordinary horizons and warm every native path.
    rnd.shuffle(jobs)
    for t in jobs:
        execute(t)
        if t[0] == 'horizon':
            end = stop+t[2]
            for d, b in enumerate(DEPTHS):
                _, expected = engine.run(x[start:end], h[start:end], b, start, entry[d])
                ensure(np.array_equal(out[d, :job.head], ordinary[b][start:end]) and
                       expected == state[d].tolist(), ('shorter suffix', t))
    for _ in range(args.rounds):
        rnd.shuffle(jobs)
        for order, t in enumerate(jobs):
            log[t].append(execute(t))
            positions[t].append(order)
    stream = [('e2e_stream', op, rem, 1) for op in range(7)]
    for t in stream:
        log[t], positions[t] = [], []
    for _ in range(args.stream_rounds):
        rnd.shuffle(stream)
        for order, t in enumerate(stream):
            log[t].append(execute(t))
            positions[t].append(order)
    for t in sorted(log, key=lambda v: (v[0], v[1], v[2])):
        phase, op, tail, reps = t
        yield dict(phase=phase, method=METHODS[op], file=name, tail_frames=tail,
                   tail_seconds=tail/48000, rounds=len(log[t]), repeats=reps,
                   **summarize(log[t]), order=packed_json(positions[t]),
                   **{k: v for k, v in meta.items() if k != 'file'},
                   **(checks[op] if phase.startswith('e2e') else {}))


def main():
    p = argparse.ArgumentParser(description='Measure three-output edits on the 24 PCM files.')
    p.add_argument('pcm', type=Path)
    p.add_argument('out', type=Path)
    p.add_argument('--data', type=Path, default=HERE.parent/'数据')
    p.add_argument('--work', type=Path, default=Path('cost_build'))
    p.add_argument('--dll', type=Path, nargs=3, metavar=('ENGINE', 'RAPID', 'CASCADE'))
    p.add_argument('--rounds', type=int, default=21)
    p.add_argument('--stream-rounds', type=int, default=9)
    p.add_argument('--only', nargs='+')
    args = p.parse_args()
    if min(args.rounds, args.stream_rounds) < 3 or args.out.exists():
        p.error('choose at least 3 rounds and a new output file')
    cases = dataset(args)
    native, dll = compile_native(args)
    engine = Engine(dll[0])
    overhead = native.overhead()
    tick = time.perf_counter_ns()
    table = anchors()
    load = (time.perf_counter_ns()-tick)/1e6
    ensure(ct.sizeof(table) == 2**24, 'table size')
    opt = Opt(dll[1])
    casc = Cascade(dll[2], off=13, flags=3)
    print('timer ns', overhead, 'first anchors() ms', load, flush=True)
    arena = np.full(ARENA, 37, dtype=np.uint8)
    rows = []
    for pos, rec in enumerate(cases):
        batch = list(one(args, native, engine, opt, casc, arena, rec))
        print(pos, rec[1]['name'], {r['method']: round(r['median_us'], 3)
              for r in batch if r['phase'] == 'e2e'}, flush=True)
        rows += [dict(r, file_order=pos, clock_ns=overhead, load_ms=load) for r in batch]
    fields = list(dict.fromkeys(k for r in rows for k in r))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', dir=args.out.parent, prefix='cost_', suffix='.tmp',
                                     newline='', encoding='utf8', delete=False) as f:
        writer = csv.DictWriter(f, fields)
        writer.writeheader()
        writer.writerows(rows)
    report(f.name)
    Path(f.name).rename(args.out)
    print('rows', len(rows), 'sha256', sha256(args.out.read_bytes()).hexdigest())


if __name__ == '__main__':
    main()

