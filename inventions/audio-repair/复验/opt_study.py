"""Audio population fixed before performing the per-layer assignments.
Inputs: prior per-window CSVs, the exact original waveforms or derived PCM.
"""
from study import *
import ast,statistics
from adapt import Opt
def one(eng,opt,r,x,mode,chosen):
    hi=mode=='click'
    st,n=int(r['start']),int(r['n'])
    pad=max(8-n,0);begin=0 if int(r['from_zero']) else st-pad-4096
    end=st+n;tail=int(r['tail']);pos=end-4
    if hi:
        x,y=x
        target=y[st:end]
        g=57345;curve=np.full(n,g,'<i4')
    else:
        g=G0;curve=np.asarray(sample(x,st,n),'<i4');target=x[st:end]
    ensure(sha(target)==r['new_sha'] and sha(curve)==r['levels_sha'],'edit mismatch')
    X=x[begin:end+tail];G=np.full(len(X),g,'<i4')
    Y=X.copy();H=G.copy()
    Y[st-begin:end-begin]=target;H[st-begin:end-begin]=curve
    L=pos-begin
    product=Y[L:L+4].astype('i8')*H[L:L+4,None]
    entry={};old={};plain={};ref={};base={};normal={}
    def run(x,g,b,o,z=(0,0,0,0),p=None):return eng.run(x,g,b,o,z,p,hi=hi)
    for b in DEPTHS:
        _,entry[b]=run(Y[:L],H[:L],b,begin)
        _,old[b]=run(X[:L+4],G[:L+4],b,begin)
        normal[b],plain[b]=run(Y[L:L+4],H[L:L+4],b,pos,entry[b])
    args=(pos,old[16],plain[16])
    data=[]
    for label in ('four','word','pcm'):
        t0=t()
        if label=='four':p=plan4(4,*args)
        else:p=opt.plan(*args,product,entry,mode=label)
        dt=(t()-t0)*1000
        if label!='four':
            recovered=opt.inverse(*args,product,entry,p,mode=label)
            ensure(tuple(tuple(map(int,v)) for v in recovered)==tuple(tuple(digit(pos,i,c) for i in range(4)) for c in range(2)),'inverse')
        for b in DEPTHS:
            q=1<<(40-b);a=chosen[b]
            y,s=run(Y[L:L+4],H[L:L+4],b,pos,entry[b],p)
            ensure(s==old[b] and s==ast.literal_eval(a['old_end']),'terminal')
            pk=peak(p,pos,q)
            ensure(pk*5<=2*(q-1),'word bound')
            if b not in base:base[b]=run(X[L+4:],G[L+4:],b,pos+4,old[b])[0]
            # Re-run one continuous pass from the original test entry.
            full,last=run(Y,H,b,begin,p={2*L+i:v for i,v in p.items()})
            ensure(np.array_equal(full[L:L+4],y) and np.array_equal(full[L+4:],base[b]),'suffix')
            d=y.astype('i8')-normal[b];sse=int(np.sum(d*d))
            if label=='four':ensure(sha(full)==a['continuous_sha'] and sse==int(a['sse']),'original')
            data.append(dict(file=r['file'],kind=mode,case=r['case'],start=st,n=n,depth=b,mode=label,
                 us_plan=round(dt*1000,2) if b==16 else '',changes=int(np.count_nonzero(d)),sse=sse,
                 pre_changes=int(np.count_nonzero(d[:max(0,4-n)])),maxcode=int(np.max(abs(d))),ratio=pk/q,tail=len(base[b]),tail_changes=0,sha=sha(full),
                 mask4=json.dumps(sorted(p.items()),separators=(',',':'))))
    return data
def study(eng,opt,f,pcm,audio):
    rows=[a for a in csv.DictReader(f.open(encoding='utf8')) if a.get('method')=='four']
    result=[];prev=None
    for i in range(0,len(rows),3):
        r=rows[i];name=r['file']
        if name!=prev:
            if f.stem=='click':
                sources=list(audio.glob(name+'.*'));ensure(len(sources)==1,'source')
                x=ff24(sources[0])[:2]
            else:x=np.fromfile(pcm/(name+'.pcm'),'<i2').reshape(-1,2)
            prev=name
        result.extend(one(eng,opt,r,x,f.stem,{int(y['depth']):y for y in rows[i:i+3]}))
    return result
if __name__=='__main__':
    eng=Engine(sys.argv[1]);opt=Opt(sys.argv[2]);load_cert(Path(__file__).with_name('pairs.bin'))
    data,pcm,audio=map(Path,sys.argv[3:6])
    rows=[]
    for name in ('click','new'):
        rows.extend(study(eng,opt,data/(name+'.csv'),pcm,audio))
        print(name,len(rows),flush=True)
    write(data/'adaptive.csv',rows)
