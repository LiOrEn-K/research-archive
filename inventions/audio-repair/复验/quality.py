"""Full 4..7 frame event sweep. Example from 复验:
python -B quality.py engine.dll assign.dll pcm audio ../数据 pcm_all.csv 3
For rapid solver pass the rapid library and 'pcm' unchanged.
"""
from pathlib import Path
from hashlib import sha256
import csv,sys,struct,time
import numpy as np
from concurrent.futures import ProcessPoolExecutor
from adapt import Opt
from cascade import Cascade
import census as c
from study import write
from core import digit
from four import plan4
def run(args):
    renderer,library,mode,file,ref,observed=args
    eng=c.Engine(renderer);locked=mode=='safe';restriction=mode in ('safe','unlocked')
    if restriction:op=Cascade(library,off=13,flags=3 if locked else 0);mode='pcm'
    else:op=Opt(library)
    X,Y,sz,clips=c.decode(file);counts,windows=c.events(X,Y)
    c.check(sha256(X.tobytes()).hexdigest()==observed['src_sha'] and
            sha256(Y.tobytes()).hexdigest()==observed['ff_sha'],'decoded audio mismatch')
    c.check(len(windows)==int(ref['events']),file.name)
    poshash=sha256()
    gains=np.full(c.CUT+c.POST,c.GAIN,dtype='<i4')
    rows=[]
    for start,stop in windows:
        t0=stop-4;origin=stop-c.CUT;poshash.update(struct.pack('<II',start,stop))
        old=X[origin:stop+c.POST];new=old.copy()
        new[start-origin:c.CUT]=Y[start:stop]
        products=Y[t0:stop].astype('i8')*c.GAIN
        # All edited samples within a selected run; all others are unchanged.
        A=tuple(digit(t0,i//2,i%2) for i in range(8))
        entries={};before={};normal={};terminal={};plain={}
        def render(x,o,depth,state=(0,0,0,0),plan=None):
            return eng.run(x,gains[:len(x)],depth,o,state,plan,hi=True)
        for b in c.DEPTHS:
            _,entries[b]=render(new[:c.CUT-4],origin,b)
            _,terminal[b]=render(old[:c.CUT],origin,b)
            normal[b],plain[b]=render(Y[t0:stop],t0,b,entries[b])
        r=terminal[16];s=plain[16]
        base=plan4(4,t0,r,s)
        begin=time.perf_counter_ns()
        p=op.plan(t0,r,s,products,entries,mode=mode)
        usec=(time.perf_counter_ns()-begin)//1000
        check=op.inverse(t0,r,s,products,entries,p,mode=mode)
        c.check(tuple(tuple(z) for z in check)==(A[::2],A[1::2]),'decode')
        goals=c.targets(X[start:stop],Y[start:stop])
        goals=[(u,v+(start-t0)*u) for u,v in goals]
        data=dict(file=file.stem,start=start,n=stop-start,us=usec,
                  mask_sha=sha256(struct.pack('<8I',*[p.get(i,0) for i in range(8)])).hexdigest())
        for b in c.DEPTHS:
            q=1<<(40-b);peak=c.check_words(A,p,q,goals,(file.name,b,start))
            c.check(peak*5<=2*(q-1) and all(0<=i<8 for i in p),'bound')
            y,end=render(Y[t0:stop],t0,b,entries[b],p)
            fixed,fe=render(Y[t0:stop],t0,b,entries[b],base)
            c.check(end==fe==terminal[b],'state')
            whole,last=render(new,origin,b,plan={2*(c.CUT-4)+i:m for i,m in p.items()})
            back,orig=render(old,origin,b)
            c.check(np.array_equal(whole[:start-origin],back[:start-origin]) and
                    np.array_equal(whole[c.CUT-4:c.CUT],y) and last==orig and
                    np.array_equal(whole[c.CUT:],back[c.CUT:]),'outside')
            d=y.astype('i8')-normal[b];d0=fixed.astype('i8')-normal[b]
            if locked:
                for ch in (0,1):
                    def metric(v):
                        h=abs(v[:,ch])
                        return (int((h*h).sum()),int(h.max()),int(np.count_nonzero(h)))
                    c.check(all(z<=w for z,w in zip(metric(d),metric(d0))),'local regression')
            data.update({k+str(b):int(v) for k,v in dict(sse=(d*d).sum(),base=(d0*d0).sum(),
                        peak=peak,worst=abs(d).max(),changes=np.count_nonzero(d),post=0).items()})
        rows.append(data)
    c.check(poshash.hexdigest()==ref['intervals_sha'],'coordinates')
    print(file.name,len(rows),sum(r['sse16'] for r in rows),flush=True)
    return rows
if __name__=='__main__':
    lib,dll,mode=sys.argv[1:4];audio,data=map(Path,sys.argv[4:6]);out=data/sys.argv[6]
    if out.exists():raise FileExistsError(out)
    refs=[r for r in csv.DictReader((data/'census.csv').open()) if r['depth']=='16' and r['method']=='four']
    def single(r):
        files=list(audio.glob(r['file']+'.*'))
        c.check(len(files)==1,'missing or duplicate file')
        return files[0]
    observed={r['file']:r for r in csv.DictReader((data/'events.csv').open())}
    tasks=[(lib,dll,mode,single(r),r,observed[r['file']]) for r in refs]
    with ProcessPoolExecutor(max_workers=int(sys.argv[7])) as pool:
        rows=[r for chunk in pool.map(run,tasks) for r in chunk]
    write(out,rows)
