"""Independent replay: write raw timing logs outside the package by default."""
import json,subprocess as sp,statistics as ss,hashlib,zlib,csv,random,sys,time
from pathlib import Path
P=Path(__file__).resolve().parent
digest=lambda v:hashlib.sha256(v).hexdigest()
load=lambda name:json.loads((P/name).read_text(encoding='utf8'))
def call(i,mode,sector=False):
    args=[str(P/('checkpoint.exe' if mode=='cp' else 'bridge.exe')),i['path'],i['size'],i['crc'],i['gap']]
    if mode!='cp':args.append(mode)
    if sector:args.extend([512,i['phase']])
    start=time.perf_counter()
    p=sp.run(list(map(str,args)),cwd=P,capture_output=True,timeout=180)
    if p.returncode:raise RuntimeError((args,p.stderr))
    r=json.loads(p.stdout)
    r['wall_ms']=(time.perf_counter()-start)*1000
    return r
def decode(i,d,hits):
    result=set()
    for j in hits:
        if not 0<=j<=len(d)-i['gap']: raise ValueError('cut range')
        v=d[:j]+d[j+i['gap']:]
        o=zlib.decompressobj(-15);t=o.decompress(v,i['size']+1)
        if not(o.eof and not o.unused_data and not o.unconsumed_tail and len(t)==i['size'] and zlib.crc32(t)==int(i['crc'],16)): raise ValueError('invalid hit')
        result.add((digest(v),digest(t)))
    return sorted(result)
def bench():
    inputs=load('inputs.json')
    if len(set(i['id'] for i in inputs))!=len(inputs) or len(inputs)!=34:raise ValueError('input list')
    rng=random.Random(42173);rows=[]; predictions={};log=[]
    for i in inputs:
        d=(P/i['path']).read_bytes()
        if digest(d)!=i['sha']:raise ValueError(i['path'])
        for sector in ([False,True] if i['phase']!=None else [False]):
            modes=[0,5,6,1,4]
            if sector or i['phase']==None:modes+=['cp']
            if i['phase']==None:modes.append(2)
            rr={m:[] for m in modes+[3]}
            for k in range(3):
                rng.shuffle(modes)
                for m in modes+([3] if k==0 else []):
                    s=call(i,m,sector);rr[m].append(s)
                    log.append(dict(id=i['id'],sector=sector,mode=m,trial=k,**s))
            audit=rr[3][0];s=rr[0][0]
            if not s['hits'] or any(a['hits']!=s['hits'] for v in rr.values() for a in v) or audit['checked']!=s['queries']:raise ValueError((i['id'],rr))
            r=dict(id=i['id'],grid=512 if sector else 1,tests=(len(d)-i['gap']-(i['phase'] if sector else 0))//(512 if sector else 1)+1)
            r.update({k:s[k] for k in ['queries','roots','forks','suffix_sum','visited','undo','bridge_bytes','headers']})
            r.update(strategy='project' if rr[6][0]['propagated'] else 'checkpoint',cuts='|'.join(map(str,s['hits'])))
            for m,values in rr.items():
                if m!=3:r['ms_'+str(m)]=ss.median(v['ms'] for v in values)
            key=i['id'],sector
            predictions[key]=decode(i,d,s['hits']);rows.append(r)
        print(i['id'],flush=True)
    answers=load('answers.json')
    if len(rows)!=len(predictions) or len(rows)!=49 or set(answers)!={i['id'] for i in inputs}:raise ValueError('count')
    for (key,sector),a in predictions.items():
        if a!=[(answers[key]['repaired'],answers[key]['decoded'])]:raise ValueError(key)
    path=Path(sys.argv[1] if len(sys.argv)>1 else 'my_results')
    path.mkdir(exist_ok=True)
    (path/'timings.json').write_text(json.dumps(log,indent=1),encoding='utf8')
    with (path/'metrics.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,list(dict.fromkeys(k for r in rows for k in r)));w.writeheader();w.writerows(rows)
    print('PASS',len(rows),'conditions',len(log),'runs; timings exclude process start and input read')
if __name__=='__main__':bench()