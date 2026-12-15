"""Stronger initial map. Equal digit-cost assignments on ALL six layers.
Does not overwrite or substitute the delivery's reference pairs.bin.
Usage: python anchor_study.py engine.dll rapid.dll cascade.dll audio DATA output.csv [jobs]
"""
from study import *
from adapt import Opt
import four, census as c
from cascade import Cascade
from guard import _U8
from concurrent.futures import ProcessPoolExecutor
from tempfile import TemporaryDirectory
from functools import lru_cache
def build(solver,out):
    data=bytearray(256**3)
    zero=(0,)*4
    for g in range(256):
        for h in range(g,256):
            m=bytes(range(256)) if g==h else solver.matching(12,g,h,zero,zero,zero,zero,(0,0),'word')
            i=(256*g+h)*256;j=(256*h+g)*256
            data[i:i+256]=m;data[j:j+256]=four.inv(m)
    from proof4 import certify
    witness=b''.join(data[(g*256+g+1)*256:(g+1)*65536] for g in range(256))
    certify(witness)
    out.write_bytes(data)
@lru_cache(1)
def start(library,renderer,path):
    op=Cascade(library)
    tbl=Path(path).read_bytes();op.anchor=(_U8*len(tbl)).from_buffer_copy(tbl)
    return op,Engine(renderer),tbl
def work(args):
    file,lib,renderer,tmp,obs=args
    op,eng,tbl=start(lib,renderer,tmp)
    src,dst,_,_=c.decode(file)
    c.check(sha(src)==obs['src_sha'] and sha(dst)==obs['ff_sha'],'input')
    _,windows=c.events(src,dst)
    def alternate(g,h):
        i=(g*256+h)*256
        return tbl[i:i+256]
    # Scoped dynamic binding; both the inverse and the Python baseline use it.
    saved=four.table
    try:
        four.table=alternate
        out=[]
        G=np.full(c.CUT,57345,'<i4')
        for s,t in windows:
            x=src[t-c.CUT:t];y=x.copy();y[s-t:]=dst[s:t]
            def st(inp,b):return eng.run(inp,G[:len(inp)],b,t-c.CUT,hi=True)[1]
            e={b:st(y[:-4],b) for b in DEPTHS};ref={b:st(x,b) for b in DEPTHS}
            z=st(y,16);args=(t-4,ref[16],z,dst[t-4:t].astype('i8')*57345,e)
            fixed=plan4(4,t-4,ref[16],z);safe=op.plan(*args)
            ensure(op.inverse(*args,safe)==[tuple(digit(t-4,i,k) for i in range(4)) for k in (0,1)],'inverse')
            rec=dict(file=file.stem,start=s,n=t-s)
            for b in DEPTHS:
                def y4(p):return eng.run(dst[t-4:t],G[:4],b,t-4,e[b],p,hi=True)
                a0=y4({})[0].astype('i8');a1,l1=y4(fixed);a2,l2=y4(safe)
                ensure(l1==l2==ref[b],'end')
                q=1<<(40-b);ensure(max(peak(p,t-4,q) for p in (safe,fixed))*5<=2*(q-1),'bound')
                for k in (0,1):
                    d=abs(a1[:,k]-a0[:,k]);f=abs(a2[:,k]-a0[:,k])
                    ensure(f.max()<=d.max() and np.count_nonzero(f)<=np.count_nonzero(d) and f@f<=d@d,'regression')
                rec['base'+str(b)]=int(np.sum((a1-a0)**2));rec['sse'+str(b)]=int(np.sum((a2-a0)**2))
            out.append(rec)
        print(file.name,len(out),flush=True)
        return out
    finally:four.table=saved
if __name__=='__main__':
    renderer,fast,lib=sys.argv[1:4];audio,data,out=map(Path,sys.argv[4:7])
    obs={a['file']:a for a in csv.DictReader((data/'events.csv').open())}
    with TemporaryDirectory() as d:
        tmp=Path(d)/'table';build(Opt(fast),tmp)
        jobs=[(f,lib,renderer,tmp,obs[f.stem]) for f in sorted(audio.iterdir()) if f.stem in obs]
        with ProcessPoolExecutor(max_workers=int(sys.argv[7]) if len(sys.argv)>7 else 2) as pool:
            rows=[r for part in pool.map(work,jobs) for r in part]
        write(out,rows)
