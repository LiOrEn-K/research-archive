"""Sequential controls, applied only to the specified development cases or post-selected F2 hits.
Use: python simple2.py dev new.jsonl
     python simple2.py fresh new.jsonl
     python simple2.py focal-noble new.jsonl
No F1 or F2 offsets inside the uncompressed stream, edits, masks, or sector values are imported.
"""
import collections
import concurrent.futures
import hashlib
import json
from pathlib import Path
import re
import sys
import zlib
from twotest import targets
from prospect import stock
from multi import physical, verify_manifest
from lens import anchor, solve
from bench import root, P, hd, read, plain, must, extract, contexts, transcribe, closebit, positions

# Group 0: unchanged left-anchor reconstruction. Group 1: three rules already used
# in the earlier single-sector controls. Groups 2-3: exploratory extensions.
RULES = [
    ('rstrip', rb'[ \t]+\n', b'\n'),
    ('paragraph', rb'\n\.PP\n', b'\n.P\n'),
    ('apostrophe', rb"\\'", b"'"),
    ('compress_blanks', rb'[ \t]{2,}', b' '),
    ('double_newline', rb'\n\n+', b'\n'),
    ('drop_roff_paragraph', rb'\n\.PP\n', b'\n'),
    ('unescape_hyphen', rb'\\-', b'-'),
    ('unescape_dot', rb'\\\.', b'.'),
    ('drop_quotes', rb'["\x27]', b''),
    ('trim_before_punctuation', rb'[ \t]+([;,:.])', rb'\1'),
    ('trim_after_newline', rb'\n[ \t]+', b'\n'),
    ('drop_CR', rb'\r\n', b'\n'),
    ('double_dot', rb'\.{2,}', b''),
    ('strip_double_space', rb'  ', b' '),
]
def variants(word):
    yield 0,'raw',word
    for ix,(name,pattern,repl) in enumerate(RULES):
        out = re.sub(pattern,repl,word)
        if out != word:
            yield (1 if ix<3 else 2),name,out
    # Independent single-site normalization, at most 12 sites for each rule.
    for name,pattern,repl in RULES:
        for j,m in enumerate(re.finditer(pattern,word)):
            if j>=12 or m.start()>=2304:
                break
            yield 3,name+'@'+str(m.start()),word[:m.start()]+m.expand(repl)+word[m.end():]


def proposals(before, right, donor, context, stats):
    if context is None:
        return {}
    p,H,h,m = context
    keep = 8*len(before)-p
    low = int.from_bytes(before[p//8:],'little')>>(p%8)
    high = int.from_bytes(right[:8],'little')
    locs = list(dict.fromkeys(list(positions(H,donor))+anchor(H,donor)))
    words = {}
    for loc in locs:
        for tier,rule,data in variants(donor[loc:loc+6144]):
            if data not in words or tier<words[data][0]:
                words[data] = tier,rule,loc
    stats['anchors'] += len(locs)
    result = {}
    for data,(tier,rule,loc) in words.items():
        stats['recode']+=1
        trial = closebit(transcribe(H,data,9),h,keep+4096,keep,low,high)
        if trial is None:
            continue
        patch,used,more,j = trial
        if more>min(8,len(right))*8:
            continue
        if patch not in result or tier<result[patch][0]:
            result[patch] = tier,rule,loc
    stats['distinct_patches']+=len(result)
    return result


def search(first, mid, last, donor):
    stats, second, fs = (collections.Counter() for _ in range(3))
    ctx = next(contexts(first,[len(first)]))[1]
    drafts = proposals(first,mid,donor,ctx,stats)
    results = []
    for b,method in drafts.items():
        prefix = first+b+mid
        state = next(contexts(prefix,[len(prefix)]))[1]
        if not state:
            second['bad_state']+=1
            continue
        for c,method2 in proposals(prefix,last,donor,state,second).items():
            try:
                plain(prefix+c+last)
            except (ValueError,zlib.error):
                continue
            results.append(('seq',b,c,method,method2))
        # Every surviving first draft is submitted; the checksum isn't used to select it.
        local = collections.Counter()
        try:
            for c,meta in solve(prefix,last,donor,state,local):
                results.append(('then_F1',b,c,method,meta['op']))
        except zlib.error:
            fs['invalid_stream']+=1
        fs.update(local)
    return drafts,results,dict(first=stats,second=second,F1=fs)


def run(inp):
    x,y,manifest,c,f = inp
    donor = plain(extract(y))
    with (root/x['image']).open('rb', buffering=0) as w:
        md = verify_manifest(w,x,manifest)
        must(f-c>=1024 and f+521<=x['size'])
        left = physical(w,x['runs'],0,c)
        mid = physical(w,x['runs'],c+512,f)
        tail = physical(w,x['runs'],f+512,x['size'])
        drafts,results,counts = search(left,mid,tail,donor)
        approved = []
        for name,u,v,one,two in results:
            reconstructed = left+u+mid+v+tail
            if hashlib.md5(reconstructed).hexdigest()==md:
                approved.append((name,u,v,one,two))
        truth = physical(w,x['runs'],0,x['size'])
    must(hd(truth)==x['sha256'] and hashlib.md5(truth).hexdigest()==md)
    scored = []
    for name,u,v,one,two in approved:
        must(left+u+mid+v+tail==truth)
        level = max(one[0],two[0]) if name=='seq' else one[0]
        scored.append(dict(method=name,tier=level,first=one,second=two))
    must(len(approved)==sum(left+u+mid+v+tail==truth for _,u,v,_,_ in results))
    return dict(path=x['path'],sha=x['sha256'],old=y['sha256'],cuts=[c,f],
                first_correct=drafts.get(truth[c:c+512]),counts=counts,
                gzip_pass=len(results),md5=md,exact=scored)


def inputs(label):
    if label=='dev':
        rows = list(targets())
        must(len(rows)==29)
        return rows
    jobs = list(stock(label))
    jobs.sort(key=lambda z:-z[0]['size'])
    data = P.parent/'实测'/('F2-'+label+'.jsonl')
    records = list(map(json.loads,data.read_text('utf8').splitlines()))
    must(len(jobs)==len(records))
    found = {}
    for (x,y,manifest,idx),r in zip(jobs,records):
        must(r['sha']==x['sha256'] and r['offsets']==idx)
        for t in r['hits']:
            if t['exact']:
                c,f = t['cuts']
                must(c in idx and f==c+1024)
                found[(x['sha256'],c,f)] = x,y,manifest,c,f
    return list(found.values())


def main(label,out):
    must(label in ('dev','fresh','focal-noble'))
    must(not out.exists())
    for name,pin in read(P.parent/'实测/外检冻结.json')['frozen'].items():
        must(hd((P/name).read_bytes())==pin)
    tasks = inputs(label)
    with concurrent.futures.ProcessPoolExecutor(3) as pool:
        rows = list(pool.map(run,tasks))
    print(label,len(rows),'distinct targets',len({r['sha'] for r in rows}))
    for k in range(4):
        print(k,'first',sum(bool(r['first_correct']) and r['first_correct'][0]<=k for r in rows),
              {name:sum(any(e['method']==name and e['tier']<=k for e in r['exact']) for r in rows)
               for name in ['seq','then_F1']},
              'union',sum(any(e['tier']<=k for e in r['exact']) for r in rows))
    with out.open('x',encoding='utf8') as w:
        for r in rows:
            print(json.dumps(r,ensure_ascii=False),file=w)


if __name__=='__main__':
    main(sys.argv[1],Path(sys.argv[2]))
