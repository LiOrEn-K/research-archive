"""Supplement to the fixed four one-sector trials, not part of the frozen code.
From 叶脉: py -3.12 再铸/程序/multi.py new-results.jsonl
Select k=1..4 lowest offsets out of the original four; coalesce adjacent gaps.
4 KiB: smallest SHA256(path + '#' + decimal byte offset) among eligible offsets.
Input: two extracted ext4 partition files in 留出; output: a new JSONL only.
"""
import collections
import hashlib
import json
import os
import sys
import time
import zlib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from bench import P, root, hd, extract, read, pairs, cuts
from graft import contexts, must, plain
from recast import positions, transcribe, closebit

PIN = 'a18fcc0dc4d04a924f92861531b9c87d0a40c18a0b2f459d0c7d4a8922fd71b2'
CAP = 16


def ranges(positions_, width, size):
    """Input offsets are increasing, block-aligned and internal."""
    blocks = []
    for off in positions_:
        must(off >= width and off % width == 0 and off + width + 9 <= size)
        if blocks and blocks[-1][1] == off:
            blocks[-1][1] += width
        else:
            must(not blocks or blocks[-1][1] < off)
            blocks.append([off, off + width])
    return blocks


def physical(fp, runs, start, stop):
    """Read only the requested logical interval, including across extents."""
    result, logical = [], 0
    for disk, n in runs:
        a = max(start, logical)
        b = min(stop, logical + n)
        if a < b:
            fp.seek(disk + a - logical)
            chunk = fp.read(b - a)
            must(len(chunk) == b - a)
            result.append(chunk)
        logical += n
        if logical >= stop:
            break
    data = b''.join(result)
    must(len(data) == stop - start)
    return data


def fragments(fp, runs, size, blocks):
    prev, pieces, widths = 0, [], []
    for a, b in blocks:
        pieces.append(physical(fp, runs, prev, a))
        widths.append(b - a)
        prev = b
    pieces.append(physical(fp, runs, prev, size))
    return pieces, widths


def propose(prefix, following, width, donor, stats):
    ctx = next(contexts(prefix, [len(prefix)]))[1]
    if not ctx:
        stats['no_table'] += 1
        return
    p, init, book, _ = ctx
    keep = 8 * len(prefix) - p
    left = int.from_bytes(prefix[p // 8:], 'little') >> (p % 8)
    right = int.from_bytes(following[:8], 'little')
    # One 6 KiB donor window per contiguous 512 B, except 64 KiB for 4 KiB.
    total = 65536 if width == 4096 else (width // 512) * 6144
    anchored = False
    for loc in positions(init, donor):
        anchored = True
        stats['anchors'] += 1
        guess = closebit(transcribe(init, donor[loc:loc + total], 9),
                         book, keep + 8 * width, keep, left, right)
        if guess is None:
            continue
        patch, used, more, commands = guess
        if more > 8 * min(8, len(following)):
            continue
        must(len(patch) == width)
        yield patch, [loc, used, more, keep, commands]
    if not anchored:
        stats['no_anchor'] += 1


def resolve(pieces, widths, donor, expected):
    """No whole target, target digest other than the manifest, or target path."""
    must(1 <= len(widths) <= 4 and len(pieces) == 1 + len(widths))
    must(len(pieces[0]) >= 512 and len(pieces[-1]) >= 9)
    must(all(len(s) >= 512 for s in pieces[1:-1]))
    must(all(w in (512, 1024, 1536, 2048, 4096) for w in widths))
    states = {pieces[0]: []}
    track = []
    for width, following in zip(widths, pieces[1:]):
        pending, stats = {}, collections.Counter()
        for prefix, history in states.items():
            for patch, event in propose(prefix, following, width, donor, stats):
                data = prefix + patch + following
                if data in pending:
                    continue
                if len(pending) >= CAP:
                    stats['over_cap'] += 1
                    continue
                pending[data] = history + [event]
        track.append(dict(stats, retained=len(pending)))
        if not pending:
            return None, dict(result='no_patch', steps=track)
        states = pending
    accepted, passed = [], 0
    for trial, events in states.items():
        try:
            plain(trial)
        except (ValueError, zlib.error):
            continue
        passed += 1
        if hashlib.md5(trial).hexdigest() == expected:
            accepted.append((trial, events))
    details = dict(steps=track, gzip=passed, manifest=len(accepted))
    if len(accepted) != 1:
        why = 'ambiguous' if accepted else ('md5' if passed else 'gzip')
        return None, dict(details, result=why)
    repaired, events = accepted[0]
    return repaired, dict(details, result='approved', events=events)


def verify_manifest(fp, x, manifest):
    must(manifest['image'] == x['image'] and manifest['path'] == x['md5_path'])
    for a, n in x['runs']:
        must(all(a + n <= b or b + m <= a for b, m in manifest['runs']))
    data = physical(fp, manifest['runs'], 0, manifest['size'])
    must(hd(data) == manifest['sha256'] and x['md5_line'] >= 1)
    line = data.splitlines()[x['md5_line'] - 1]
    must(line[32:34] in (b'  ', b' *') and '/' + line[34:].decode().lstrip('/') == x['path'])
    expected = line[:32].decode().lower()
    must(expected == x['md5_expected'])
    return expected


def cases(x):
    offsets = cuts(x, 4)
    must(len(offsets) == 4)
    for k in range(1, 5):
        yield str(k), offsets[:k], 512
    eligible = range(4096, x['size'] - 4104, 4096)
    if eligible:
        off = min(eligible, key=lambda n: hd((x['path'] + '#' + str(n)).encode()))
        yield '4KiB', [off], 4096


def run(item):
    x, y, manifest, unseen = item
    d = plain(extract(y))
    output = []
    with (root / x['image']).open('rb', buffering=0) as fp:
        expected = verify_manifest(fp, x, manifest)
        for case, offsets, width in cases(x):
            blocks = ranges(offsets, width, x['size'])
            chunks, gaps = fragments(fp, x['runs'], x['size'], blocks)
            repaired, log = resolve(chunks, gaps, d, expected)
            output.append((repaired, dict(log, case=case, offsets=offsets, spans=blocks)))
    # Reveal all reference bytes only after every independent search on this file.
    original = extract(x)
    must(hashlib.md5(original).hexdigest() == expected)
    tests = []
    for candidate, row in output:
        row['exact'] = candidate == original
        if candidate is not None:
            row['recovered_sha256'] = hd(candidate)
        tests.append(row)
    return dict(path=x['path'], new=x['sha256'], old=y['sha256'], md5=expected,
                unseen=unseen, size=x['size'], tests=tests)


def inputs():
    source = P.parent / '实测/冻结方案.json'
    must(hd(source.read_bytes()) == PIN)
    plan = read(source)
    for name in ('bench.py', 'graft.py', 'recast.py'):
        must(hd((P / name).read_bytes()) == plan['frozen'][name])
    manifests = {(m['tag'], m['path']): m for m in read(root / '留出/manifests.json')}
    for (x, y), r in zip(pairs('focal-noble'), plan['pairs'], strict=True):
        must((x['path'], x['sha256'], y['sha256'], cuts(x, 4)) ==
             (r['path'], r['t'], r['d'], r['pos']))
        yield x, y, manifests[(x['tag'], x['md5_path'])], r['unseen']


def main(dest):
    t0 = time.monotonic()
    items = list(inputs())
    must(len(items) == 390)
    print(sys.version, 'zlib', zlib.ZLIB_RUNTIME_VERSION)
    print('script', hd(Path(__file__).read_bytes()), 'plan', PIN)
    summary = collections.defaultdict(collections.Counter)
    tmp = dest.with_name(dest.name + '.part')
    must(not dest.exists())
    with tmp.open('x', encoding='utf8', newline='\n') as f, ProcessPoolExecutor(4) as pool:
        for i, result in enumerate(pool.map(run, items), 1):
            print(json.dumps(result, ensure_ascii=False, separators=(',', ':')), file=f)
            for row in result['tests']:
                c = summary[row['case']]
                c.update(['n', row['result']])
                c['exact'] += row['exact']
                c['over_cap'] += any(q.get('over_cap') for q in row['steps'])
                c['wrong'] += row['result'] == 'approved' and not row['exact']
            if i % 50 == 0:
                f.flush()
                print('files', i, 'seconds', round(time.monotonic() - t0, 3), flush=True)
    # Exclusive final name, even on POSIX.
    os.link(tmp, dest)
    tmp.unlink()
    print(json.dumps(summary, indent=2))
    print('seconds', round(time.monotonic() - t0, 3), 'sha256', hd(dest.read_bytes()))
    must(not any(r['wrong'] for r in summary.values()))


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Usage: python multi.py NEW.jsonl')
    main(Path(sys.argv[1]))
