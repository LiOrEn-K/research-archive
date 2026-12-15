"""Single-gate removal: full alternative transpositions on real contexts.
Numbers count pairs of conditional ranks, not independently observed edits."""
import sys
from pathlib import Path
import numpy as np
from study import write,ff24
import census as c
from core import word,digit,DEPTHS
from four import residuals
from cascade import Cascade
from adapt import _context
def pairs():
    ii=[];jj=[]
    for s in (1,16,256):
        for i in range(4096):
            for j in range(i+s,(i//(16*s)+1)*16*s,s):ii.append(i);jj.append(j)
    return np.array(ii),np.array(jj)
left,right=pairs()
def data(eng,op,f):
    X,Y,*_=ff24(f);_,eligible=c.events(X,Y)
    if not eligible:return []
    first,stop=eligible[0];pos=stop-4
    old=X[stop-c.CUT:stop];z=old.copy();z[first-stop:]=Y[first:stop]
    run=lambda x,b:eng.run(x,np.full(len(x),57345,'<i4'),b,stop-c.CUT,hi=True)[1]
    ctx=_context(pos,z[-4:].astype('i8')*57345,{b:run(z[:-4],b) for b in DEPTHS},'pcm')
    rows=[]
    for ch,(r,t) in enumerate(residuals(run(old,16),run(z,16))):
        a=[digit(pos,i,ch) for i in range(4)]
        _,D=op.transfer(a,r,t,ch,ctx,certificate=True)
        d=np.asarray(D,'i8')
        ii=np.arange(4096);src=np.zeros_like(d)
        for h in range(3):
            src[:,2]|=((ii>>(4*h+2))&3)<<(13+4*h)
            src[:,3]|=((ii>>(4*h))&3)<<(13+4*h)
        src[:,2]|=a[2]&~(0x333<<13);src[:,3]|=a[3]&~(0x333<<13)
        src[:,0]=(a[0]-a[2]-2*a[3]+src[:,2]+2*src[:,3])%(1<<24)
        src[:,1]=(a[1]+2*a[2]+3*a[3]-2*src[:,2]-3*src[:,3])%(1<<24)
        valid=np.ones(len(left),bool)
        for b in DEPTHS:
            q=1<<(40-b)
            for i,j in ((left,right),(right,left)):
                valid&=(np.abs(src[i]%q-d[j]%q).max(1)*5<=2*(q-1))
        i=left[valid];j=right[valid];worse=np.zeros((len(i),3),bool)
        delta=np.zeros(len(i),'i8')
        for b in DEPTHS:
            def codes(A):
                e,k=ctx[2][b][2*ch:2*ch+2]
                out=[]
                for l in range(4):
                    v=ctx[1][l][ch]+2*e-k+A[:,l]%q-word(4*(pos+l)+2*ch+1)%q
                    y=(v+q//2)//q;k=e;e=v-y*q;out.append(y)
                return np.stack(out,axis=1)
            q=1<<(40-b);O=codes(src);B=codes(d)
            def score(y):
                return np.stack(((y*y).sum(1),np.abs(y).max(1),(y!=0).sum(1)),axis=1)
            base=score(B-O)
            for a0,a1 in ((i,j),(j,i)):
                change=score(B[a1]-O[a0])-base[a0]
                worse|=change>0
                delta+=change[:,0]
        rec=dict(file=f.stem,start=first,ch=ch,candidates=len(left),fits_word=len(i))
        for k,name in enumerate(('sse','peak','count')):
            loc=np.flatnonzero((delta<0)&worse[:,k]&(worse.sum(1)==1))
            rec[name]=len(loc)
            rec[name+'_example']='' if not len(loc) else '%d>%d:%d'%(i[loc[0]],j[loc[0]],delta[loc[0]])
        rows.append(rec)
    return rows
if __name__=='__main__':
    eng=c.Engine(sys.argv[1]);op=Cascade(sys.argv[2]);rows=[]
    for folder in sys.argv[4:]:
        for f in sorted(Path(folder).iterdir()):
            if f.suffix.lower() in ('.mp3','.flac','.wav'):rows.extend(data(eng,op,f))
    write(Path(sys.argv[3]),rows)
    for name in ('sse','peak','count'):print(name,sum(r[name] for r in rows),sum(bool(r[name]) for r in rows))