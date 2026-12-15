"""Matched-geometry counterfactual audit; run with a label and a new .jsonl path.
The subset comprises exact hits whose n-byte plaintext is absent from the donor.
These are tests of mechanisms given q,n,l,r, not unconditional recovery rates.
"""
from fresh import dataset
from sweep import P, hd, read, jobs, extract, plain, contexts, fix, build, search, replay, must, cuts
from suffix import candidates
import collections
import hashlib
import json
import sys
import zlib
import numpy as np


def minimum(src, dst):
    """Minimum number of replacement bytes in a *single* substring substitution."""
    p = next((k for k, (a, b) in enumerate(zip(src, dst)) if a != b), min(len(src), len(dst)))
    s = next((k for k, (a, b) in enumerate(zip(src[::-1], dst[::-1])) if a != b), min(len(src), len(dst)))
    # The two surviving sides must be disjoint in both strings.
    retained = min(p+s, len(src), len(dst))
    k = len(dst)-retained
    must(src[:p]+dst[p:p+k]+src[len(src)-(retained-p):] == dst)
    return k, p, s


def columns(prefix_crc, n, symbols, zero, var):
    """Generic black-box CRC basis: flip each bit of one unknown and all copies."""
    aliases = [[] for _ in range(n)]
    for t in np.flatnonzero(var):
        aliases[int(symbols[t])+n].append(n+int(t))
    v = bytearray(n)
    v.extend(zero.tobytes())
    origin = zlib.crc32(v, prefix_crc)
    basis = np.empty((n,8),np.uint32)
    for i, extra in enumerate(aliases):
        for j in range(8):
            v[i] = 1<<j
            for t in extra:
                v[t] = v[i]
            basis[i,j] = zlib.crc32(v, prefix_crc)^origin
        v[i] = 0
        for t in extra:
            v[t] = 0
    must(zlib.crc32(v, prefix_crc) == origin)
    return origin, basis


def effect(basis, data):
    bits = np.unpackbits(np.frombuffer(data, np.uint8), bitorder='little').reshape(-1,8)
    return np.bitwise_xor.reduce(basis*bits, axis=1)


def unindexed_double(basis, src, goal, actual):
    """Enumerate every i<j at every shift allowed by F1, without a pair index."""
    n = len(actual)
    delta = len(src)-n
    def prefix(data):
        return np.concatenate((np.zeros(1,np.uint32), np.bitwise_xor.accumulate(effect(basis,data))))
    A = prefix(src[:n])
    C = prefix(src[delta:])
    trials = survivors = hits = tracks = 0
    for u in range(1, delta):
        if u>6 and delta-u>6 and 2*u!=delta:
            continue
        tracks += 1
        B = prefix(src[u:u+n])
        right = B^C^C[-1]^np.uint32(goal)
        left = A^B
        for i in range(n):
            trials += n-i
            for idx in np.flatnonzero(right[i+1:] == left[i]):
                j = i+1+int(idx)
                survivors += 1
                if src[:i]+src[i+u:j+u]+src[j+delta:] == actual:
                    hits += 1
    must(trials == tracks*n*(n+1)//2 and hits > 0)
    return dict(pair_trials=trials, pair_crc=survivors, pair_exact_plain=hits, tracks=tracks)


def trial(label, x, y, row):
    c,n,q,l = [row[k] for k in ('c','n','q','src')]
    r = l+n+row['delta']
    a,b = extract(x), extract(y)
    d = plain(b)
    before,after = a[:c],a[c+512:]
    ctx = next(contexts(before,[c]))[1]
    # These three controls receive no true alignment or first-hand sector.
    local = fix(before,after,d,ctx)
    echo = dict(candidates(before,after,d,ctx))
    prefix = zlib.decompressobj(31).decompress(before)
    start = len(prefix)
    must(ctx[-1] == start)
    pre = zlib.crc32(prefix)
    goal,M,labels,zero,var,refs = build(after,ctx,q,n,pre)
    origin,B = columns(pre,n,labels,zero,var)
    crc = int.from_bytes(after[-8:-4],'little')
    must((origin^goal) == crc and np.array_equal(B,M))
    src = d[l:r]
    # Shared constrained edit search and replay; only matrix construction differs.
    generic = set()
    for part,_ in search(B,goal,src):
        tail = zero.copy()
        tail[var] = np.frombuffer(part,'u1')[n+labels[var]]
        packet = replay(before,after,ctx,part,tail[:320].tobytes(),q)
        if packet:
            generic.add(packet)

    # From here the actual target is used for scoring and matched-geometry ablation.
    patch = a[c:c+512]
    full = plain(a)
    actual = full[start:start+n]
    tail = full[start+n:]
    must(patch in generic and hd(patch)==row['digest'] and actual not in d)
    if x.get('md5_expected'):
        must(hashlib.md5(a).hexdigest()==x['md5_expected'])
    must(int(np.bitwise_xor.reduce(effect(B,actual)))==goal)
    base = zlib.crc32(actual,pre)
    must(zlib.crc32(tail,base)==crc and len(tail)==len(zero))
    exact_tail = zero.copy()
    exact_tail[var] = np.frombuffer(actual,'u1')[n+labels[var]]
    must(exact_tail.tobytes()==tail)
    new,p,s = minimum(src,actual)
    result = dict(tag=label, sha=x['sha256'], old=y['sha256'], path=x['path'], c=c,
        n=n, q=q, l=l, r=r, delta=r-l-n, op=row['op'], y2=patch in local, y3=patch in echo,
        direct=patch in b, generic_replay=True, identical_columns=8*n, references=refs,
        prefix_match=p, suffix_match=s, single_min_insert=new, single_min_remove=len(src)-n+new,
        single_le2=(new<=2), delete_only=(new==0), delete_1to2=(new==0 and 1<=len(src)-n<=2))
    if row['op'][0] < 0:
        result.update(unindexed_double(B,src,goal,actual))
    # Keep the true gap fixed. Is its CRC still admissible under a constant-tail model?
    # Only the variable root descendants are frozen in the first two tests.
    for name,track in [('left',d[l:l+n]),('right',d[max(0,r-n):r])]:
        if len(track) != n:
            result[name] = None
            continue
        w = zero.copy()
        w[var] = np.frombuffer(track,'u1')[n+labels[var]]
        err = int(np.count_nonzero(w != exact_tail))
        result[name] = dict(tail_errors=err, crc_ok=(zlib.crc32(w,base)==crc))
    suffix = d[r:]
    result['old_remaining'] = len(suffix)
    result['tail_len'] = len(tail)
    result['old_complete_crc_size'] = len(suffix)==len(tail) and zlib.crc32(suffix,base)==crc
    result['old_truncated_crc'] = (zlib.crc32(suffix[:len(tail)],base)==crc
                                   if len(suffix)>=len(tail) else None)
    return result


def audit(label):
    for name,sha in read(P.parent/'实测/外检冻结.json')['frozen'].items():
        must(hd((P/name).read_bytes())==sha)
    rows = list(map(json.loads,(P.parent/'实测'/('F1-'+label+'.jsonl')).read_text('utf8').splitlines()))
    inputs = list(dataset() if label=='fresh' else jobs(label,'four'))
    must(len(rows)==len(inputs))
    keys = set()
    for (x,y,_,offsets),row in zip(inputs,rows):
        must(row['sha']==x['sha256'] and row['path']==x['path'] and row['cases']==len(offsets))
        for z in row['hits']:
            if not z['exact'] or not z['unseen']:
                continue
            key = (row['sha'],z['c'])
            must(z['c'] in offsets and key not in keys)
            keys.add(key)
            yield trial(label,x,y,z)


if __name__=='__main__':
    label,outfile = sys.argv[1:]
    records = list(audit(label))
    with open(outfile,'x',encoding='utf8') as out:
        for rec in records:
            print(json.dumps(rec,ensure_ascii=False),file=out)
    print(label,len(records),collections.Counter(x['op'][0] for x in records))
