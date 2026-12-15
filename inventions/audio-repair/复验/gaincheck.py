"""One frame-set, multiple real export gains. Counts by input file; no random sampling."""
import census as c
from study import write
import csv,numpy as np, sys
from pathlib import Path
from hashlib import sha256
def run(path,events):
    src,new,_,_=c.decode(path)
    check=events[path.stem]
    assert sha256(src.tobytes()).hexdigest()==check['src_sha'] and sha256(new.tobytes()).hexdigest()==check['ff_sha']
    a=(src!=new).any(axis=1)
    edges=np.flatnonzero(np.diff(a.astype(int),prepend=0,append=0)).reshape(-1,2)
    l,r=edges.T
    ok=(r>=4104)&(r+48000<=len(src))&(r-l<=7)
    rows=[]
    # Every frame of a run, aligned to its first frame.
    for cls,mask in [('single',r-l==1),('double',r-l==2),('triple',r-l==3),('4to7',r-l>=4)]:
        st=l[ok&mask];n=(r-l)[ok&mask]
        if not len(st):continue
        z=np.arange(int(n.max()))[None,:]
        diff=(src-new).astype('i8')[st[:,None]+z,:]*(z<n[:,None])[:,:,None]
        dx=diff.sum(axis=1);dy=(diff*z[:,:,None]).sum(axis=1)
        for gain in (32768,49152,57344,57345,58982,61440):
            state=[];imposs=[]
            for dep in (16,20,24):
                q=1<<(40-dep)
                plain=((dx*gain%q!=0)|(dy*gain%q!=0)).any(axis=1)
                state.append(plain)
                if cls in ('single','double'):
                    # One or two consecutive differences are each uniquely prescribed modulo q.
                    residues=(diff*gain)%q
                    imposs.append((np.minimum(residues,q-residues)*5>2*(q-1)).any(axis=(1,2)))
            rows.append(dict(file=path.stem,kind=cls,n=len(n),gain=gain,
                 open16=state[0].sum(),open20=state[1].sum(),open24=state[2].sum(),
                 anyopen=np.any(state,axis=0).sum(),allopen=np.all(state,axis=0).sum(),
                 impossible=np.any(imposs,axis=0).sum() if imposs else ''))
    return rows
if __name__=='__main__':
    audio,events,out=map(Path,sys.argv[1:])
    data={r['file']:r for r in csv.DictReader(events.open())}
    rows=[]
    for p in sorted(audio.iterdir()):
        if p.stem in data:rows.extend(run(p,data))
    assert set(r['file'] for r in rows)==set(data)
    write(out,rows)
