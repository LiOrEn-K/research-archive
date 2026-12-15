"""R10.2 tests. No propagation through gaps by the planner. Full renders are verification only.
python dualtest.py engine.dll dual.dll C_audio D_audio E_audio results.csv --jobs 3
"""
import argparse,csv
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from campaign import inputs,selections,old_cache,read_csv,digest,COORD,ZERO,RECORD,unpack,Engine
from study import ensure,write
from core import digit
from four import plan4
from dual import Dual
from cascade import Cascade
from drift import advance,shifted,next_delta
import census as c
import numpy as np
@lru_cache(None)
def setup(a,b):return Engine(a),Cascade(b),Dual(b)
def loss(d):
    h=np.abs(d.astype('i8'))
    return np.stack([(h*h).sum(0),h.max(0),np.count_nonzero(h,axis=0)],axis=-1)
def work(task):
    (path,manifest,ref,library,dll),check=task
    x,y,*_=c.decode(path);_,events,_,_=selections(x,y)
    ensure(digest(x)==manifest['src_sha'] and digest(y)==manifest['ff_sha'] and
           digest(b''.join(COORD.pack(a,b) for a,b in events))==ref['intervals_sha'],'manifest')
    eng,solver,dual=setup(library,dll)
    G=np.full(len(x),c.GAIN,dtype='<i4');depths=c.DEPTHS
    def render(v,o,k,st=ZERO,mask=None):return eng.run(v,G[:len(v)],k,o,st,mask,hi=True)
    edited=x.copy();outside=np.ones(len(x),bool)
    for a,b in events:edited[a:b]=y[a:b];outside[a:b]=False
    old={};ends={};cache={};globalref={};chk={}
    for k in depths:
        old[k],chk[k],ends[k]=old_cache(render,x,events,k)
        globalref[k]=render(edited,0,k)[0]
    methods=['fixed','safe','dual'];tapes={m:bytearray() for m in methods}
    cache={m:{k:old[k].copy() for k in depths} for m in methods}
    virtual=ZERO;last=0;truth={k:ZERO for k in depths}
    out=[]
    for i,(a,b) in enumerate(events):
        pos=b-4;entry={};local={};final={}
        for k in depths:
            st=chk[k][i,0]
            entry[k]=render(y[a:pos],a,k,st)[1] if a<pos else st
            local[k],final[k]=render(y[pos:b],pos,k,entry[k])
        other=shifted(entry,advance(virtual,pos-last))
        virtual=next_delta(virtual,b-last,final[16],chk[16][i,1])
        expected=shifted({k:chk[k][i,1] for k in depths},virtual)
        for k in depths:
            real=render(edited[last:pos],last,k,truth[k])[1] if last<pos else truth[k]
            ensure(tuple(real)==other[k],'virtual ordinary entry')
            stream,truth[k]=render(y[pos:b],pos,k,real)
            ensure(tuple(truth[k])==expected[k] and np.array_equal(stream,globalref[k][pos:b]),'virtual ordinary exit')
        last=b
        r,s=chk[16][i,1],final[16]
        ctx=(pos,r,s,y[pos:b].astype('i8')*c.GAIN,entry)
        dual.reference(other)
        plans={'fixed':plan4(4,pos,r,s),'safe':solver.plan(*ctx),'dual':dual.plan(*ctx)}
        words=[tuple(digit(pos,l,ch) for l in range(4)) for ch in (0,1)]
        ensure(dual.inverse(*ctx,plans['dual'])==words,'dual inverse')
        if i==0:ensure(plans['dual']==plans['safe'],'first query changed')
        row=dict(file=path.stem,start=a,n=b-a,gap=a-(events[i-1][1] if i else 0),
                 entry_match=int(all(other[k]==tuple(entry[k]) for k in depths)))
        for m,p in plans.items():
            tape=RECORD.pack(a,b,*(p.get(j,0) for j in range(8)))
            tapes[m].extend(tape)
            if m=='dual':row['mask_sha']=digest(tape[8:])
            values=[]
            for k in depths:
                q=1<<(40-k)
                for j,w in p.items():
                    v=words[j%2][j//2]
                    ensure(0<=j<8 and 5*abs(v%q-(v^w)%q)<=2*(q-1),'word')
                z,state=render(y[pos:b],pos,k,entry[k],p)
                ensure(tuple(state)==tuple(chk[k][i,1]),'closure')
                if a<pos:cache[m][k][a:pos]=render(y[a:pos],a,k,chk[k][i,0])[0]
                cache[m][k][pos:b]=z
                values.append([loss(z-local[k]),loss(z-globalref[k][pos:b])])
            arr=np.array(values)
            if m=='fixed':base=arr
            for refid,tag in enumerate(('local','stream')):
                v=arr[:,refid];diff=v-base[:,refid]
                key=m+'_'+tag+'_'
                row[key+'sse']=int(v[:,:,0].sum())
                if m!='fixed':
                    row[key+'worse']=int((diff>0).any());row[key+'better']=int((diff<0).any())
                    row[key+'violations']=int((diff>0).sum())
                    if tag=='local' or m=='dual':ensure(not (diff>0).any(),'protection failed')
        out.append(row)
    summary=dict(file=path.stem,events=len(out),frames=len(x),virtual_vectors=6*len(out))
    for m in methods:
        packed=tapes[m];tape=unpack(packed,events)
        summary[m+'_mask_sha']=digest(packed)
        if m!='dual':ensure(digest(packed)==check[m+'_mask_sha'],'prior schedule')
        for k in depths:
            z,t=render(edited,0,k,ZERO,tape)
            ensure(np.array_equal(z,cache[m][k]) and np.array_equal(z[outside],old[k][outside]) and tuple(t)==tuple(ends[k]),'continuous playback')
            if m!='dual':ensure(digest(z)==check[m+'_whole_sha'+str(k)],'prior output')
            summary[m+'_sha'+str(k)]=digest(z)
            score=loss(z-globalref[k])
            if m=='dual':ensure((score<=loss(cache['fixed'][k]-globalref[k])).all(),'whole-stream regression')
            summary[m+'_sse'+str(k)]=int(score[:,0].sum())
    print(path.stem,len(out),sum(a['safe_stream_worse'] for a in out),sum(a['dual_stream_better'] for a in out),flush=True)
    return out,summary
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('engine','dll','c','d','e','out'):p.add_argument(k,type=Path)
    p.add_argument('--jobs',type=int,default=2)
    p.add_argument('--data',type=Path,default=Path(__file__).resolve().parent.parent/'数据')
    p.add_argument('--only',nargs='+')
    args=p.parse_args()
    seen={r['file']:r for r in read_csv(args.data/'campaign.csv')}
    tasks=[(v,seen[v[0].stem]) for v in inputs(args) if not args.only or v[0].stem in args.only]
    second=args.out.with_name(args.out.stem+'_files.csv')
    if args.out.exists() or second.exists():raise FileExistsError(args.out)
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:res=list(pool.map(work,tasks))
    write(args.out,[r for rows,_ in res for r in rows]);write(second,[s for _,s in res])
