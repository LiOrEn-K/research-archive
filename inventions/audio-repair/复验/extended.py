"""Additional tests outside the 4..7 frame analysis, including changed gain and length.
Usage: python -B extended.py engine.dll cascade.dll audio pcm dataDir out.csv
To test old compressor data alone, put '-' in place of audio and point dataDir to old.csv.
"""
from study import *
from cascade import Cascade
from hashlib import sha256
def test(eng,op,key,x,X,g,levels,st,start,stop,hi):
    n=stop-start;tail=48000;L=start-st
    old=x[st:stop+tail];new=old.copy();new[L:L+n]=X
    G=np.full(len(old),g,'<i4');H=G.copy();H[L:L+n]=levels
    data=dict(file=key,start=start,n=n,kind='patch' if hi else 'gain',gain=g)
    if np.array_equal(old,new) and np.array_equal(G,H):data['status']='no_edit';return data
    data['status']='tested';t0=L+n-4
    def render(src,levels,b,o,state=(0,0,0,0),plan=None):return eng.run(src,levels,b,o,state,plan,hi=hi)
    entries={};base={};raw={}
    for b in DEPTHS:
        _,entries[b]=render(new[:t0],H[:t0],b,st)
        _,base[b]=render(old[:t0+4],G[:t0+4],b,st)
        raw[b],end=render(new[t0:t0+4],H[t0:t0+4],b,stop-4,entries[b])
        if b==16:plain=end
    product=X[-4:].astype('i8')*H[t0:t0+4,None]
    context=(stop-4,base[16],plain,product,entries)
    p=op.plan(*context);fixed=plan4(4,stop-4,base[16],plain)
    ensure(op.inverse(*context,p)==[tuple(digit(stop-4,i,c) for i in range(4)) for c in (0,1)],'inverse')
    data['mask_sha']=sha256(pack('<8I',*[p.get(i,0) for i in range(8)])).hexdigest()
    for b in DEPTHS:
        q=1<<(40-b)
        ensure(peak(p,stop-4,q)*5<=2*(q-1),'word')
        a,t=render(old,G,b,st)
        w,tw=render(new,H,b,st,plan={2*t0+j:v for j,v in p.items()})
        nearest=render(X[-4:],H[t0:t0+4],b,stop-4,entries[b],fixed)[0]
        local,e=render(X[-4:],H[t0:t0+4],b,stop-4,entries[b],p)
        ensure(tw==t and e==base[b] and np.array_equal(w[t0:t0+4],local) and
               np.array_equal(a[:L],w[:L]) and np.array_equal(a[t0+4:],w[t0+4:]),'trajectory')
        def metrics(v):
            d=abs(v.astype('i8')-raw[b])
            return np.array([(d*d).sum(axis=0),d.max(axis=0),(d!=0).sum(axis=0)])
        ma,mb=metrics(local),metrics(nearest)
        ensure((ma<=mb).all(),'pointwise')
        data['base'+str(b)]=int(mb[0].sum());data['sse'+str(b)]=int(ma[0].sum())
    return data
if __name__=='__main__':
    eng=Engine(sys.argv[1]);op=Cascade(sys.argv[2]);audio=sys.argv[3];pcm,data,out=map(Path,sys.argv[4:])
    results=[]
    if audio!='-':
        observations={a['file']:a for a in csv.DictReader((data/'events.csv').open())}
        for f in sorted(Path(audio).iterdir()):
            if f.stem not in observations:continue
            x,y,_,_=ff24(f)
            ref=observations[f.stem];ensure(sha(x)==ref['src_sha'] and sha(y)==ref['ff_sha'],'audio')
            intervals=[(i,n) for i,n in ranges(x,y) if n>=8 and i>=4096 and i+n+48000<=len(x)]
            ensure(len(intervals)==int(ref['long_eligible']),'eligibility')
            for i,n in intervals:results.append(test(eng,op,f.stem,x,y[i:i+n],57345,57345,i-4096,i,i+n,True))
            print(f.stem,len(intervals),flush=True)
    source=(data/'new.csv') if audio!='-' else data/'old.csv'
    refs={(a['file'],int(a['start'])):a for a in csv.DictReader(source.open())}
    for f in sorted(pcm.glob('*.pcm')):
        x=np.fromfile(f,'<i2').reshape(-1,2)
        for j,n in enumerate((1024,2048,4800)):
            i=len(x)*(j+1)//5;target=np.asarray(sample(x,i,n),'<i4')
            ref=refs[f.stem,i]
            ensure(sha(x[i:i+n])==ref['old_sha'] and sha(target)==ref['levels_sha'],'gain identity')
            results.append(test(eng,op,f.stem,x,x[i:i+n],G0,target,i-4096,i,i+n,False))
    write(out,results)
