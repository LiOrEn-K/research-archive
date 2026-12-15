"""Enumerate conditional tapes under actual audio contexts, NOT new recordings.
Compare simple opt-out rules on the same unrestricted destinations. All references
and trajectories computed independently from the generated assignments.
"""
from study import *
from cascade import Cascade
from adapt import _context
import census as c
def stats(eng,locked,open_,X,Y,start,stop,cid):
    old=X[stop-c.CUT:stop];z=old.copy();z[start-stop:]=Y[start:stop]
    def render(x,b):return eng.run(x,np.full(len(x),57345,'<i4'),b,stop-c.CUT,hi=True)[1]
    entries={b:render(z[:-4],b) for b in DEPTHS}
    xg=z[-4:].astype('i8')*57345;pos=stop-4
    ctx=_context(pos,xg,entries,'pcm');rows=[]
    for channel,(r,t0) in enumerate(residuals(render(old,16),render(z,16))):
        a=[digit(pos,i,channel) for i in range(4)]
        P,D=locked.transfer(a,r,t0,channel,ctx,certificate=True)
        U,E=open_.transfer(a,r,t0,channel,ctx,certificate=True)
        N=len(P)
        ensure(N==4096 and D==E and len(set(P))==len(set(U))==N,'bijections')
        I=np.arange(N)
        V=np.zeros((N,4),dtype='i8')
        for h in range(3):
            V[:,2]|=((I>>(4*h+2))&3)<<(13+4*h)
            V[:,3]|=((I>>(4*h))&3)<<(13+4*h)
        V[:,2]|=a[2]&~(0x333<<13);V[:,3]|=a[3]&~(0x333<<13)
        V[:,0]=(a[0]-a[2]-2*a[3]+V[:,2]+2*V[:,3])%S
        V[:,1]=(a[1]+2*a[2]+3*a[3]-2*V[:,2]-3*V[:,3])%S
        W=np.asarray(D,'i8')
        ensure(len(set(D))==N,'anchor targets unique')
        dif=W-V
        ensure(not ((dif.sum(1)-r)%S).any() and not ((dif@np.arange(4)-t0)%S).any(),'anchors')
        B=np.asarray([word(4*(pos+i)+2*channel+1)%S for i in range(4)],'i8')
        def y(A,b):
            q=1<<(40-b)
            e,f=entries[b][2*channel:2*channel+2];res=[]
            for j in range(4):
                raw=xg[j,channel]+A[:,j]%q-B[j]%q+2*e-f
                code=(raw+q//2)//q
                f=e;e=raw-q*code;res.append(code)
            return np.stack(res,axis=1)
        src=[y(V,b) for b in DEPTHS];dst=[y(W,b) for b in DEPTHS]
        def metric(pattern):
            data=[]
            for b,i,j in zip(DEPTHS,src,dst):
                q=1<<(40-b)
                ensure(np.all(5*np.abs(W[pattern,:]%q-V%q)<=2*(q-1)),'bound')
                d=np.abs(j[pattern,:]-i)
                data.extend([(d*d).sum(1),d.max(1),(d!=0).sum(1)])
            return np.stack(data,axis=1)
        P=np.asarray(P);U=np.asarray(U)
        ref=metric(I);safe=metric(P);free=metric(U)
        ensure(np.all(safe<=ref),'pointwise')
        ok=np.all(free<=ref,axis=1)
        use=np.where(ok,U,I)
        veto=I.copy();seen=set()
        for i in range(N):
            if i in seen:continue
            loop=[]
            while i not in seen:
                loop.append(i);seen.add(i);i=U[i]
            if np.all(ok[loop]):veto[loop]=U[loop]
        ensure(len(set(veto))==N and np.all(metric(veto)<=ref),'cycle')
        rows.append(dict(file=cid,start=start,n=stop-start,ch=channel,N=N,base=int(ref[:,::3].sum()),
                         relaxed=int(free[:,::3].sum()),local=int(metric(use)[:,::3].sum()),
                         cycle=int(metric(veto)[:,::3].sum()),safe=int(safe[:,::3].sum()),
                         harmed=int(np.count_nonzero(~ok)),greedy_missing=N-len(set(use)),
                         safe_improved=int(np.count_nonzero(np.any(safe<ref,axis=1))),
                         safe_missing=N-len(set(P)),safe_harmed=0))
    return rows
if __name__=='__main__':
    eng=Engine(sys.argv[1]);locked=Cascade(sys.argv[2]);open_=Cascade(sys.argv[2],flags=0)
    rows=[]
    for folder in sys.argv[4:]:
        for f in sorted(Path(folder).iterdir()):
            if f.suffix.lower() not in ('.mp3','.flac','.wav'):continue
            x,y,*_=ff24(f);_,w=c.events(x,y)
            if w:rows.extend(stats(eng,locked,open_,x,y,*w[0],f.stem))
    write(Path(sys.argv[3]),rows)
