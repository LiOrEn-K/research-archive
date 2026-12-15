"""Validate every fast query against frozen two-reference masks.
python fasttest.py engine.dll dual.dll dualfast.dll C_audio D_audio E_audio SQAM.zip OUT
Timings: per-event forward calls; file-level sparse comparison uses only first and last edit.
"""
from dualtest import *
from dualfast import Query
from statistics import median
from time import perf_counter_ns as now
import struct,tempfile,zipfile
from holdout import ID
from itertools import groupby
def cases(args,root):
    for g,folder in [('',args.c),('唱片',args.d),('终验',args.e),('标测',None)]:
        src=args.data/g
        manifest={a['file']:a for a in read_csv(src/'events.csv')}
        full_data=args.data if folder else src
        for f,rows in groupby(read_csv(full_data/'dual.csv'),key=lambda a:a['file']):
            if f not in manifest:continue
            if folder:
                options=list(folder.glob(f+'.*'))
                ensure(len(options)==1,'missing or duplicate audio: '+f)
                audio=options[0]
            else:
                audio=root/(f+'.flac')
                with zipfile.ZipFile(args.sqam) as z:audio.write_bytes(z.read(f[1:]+'.flac'))
            x,y,*_=c.decode(audio)
            ensure(digest(x)==manifest[f]['src_sha'] and digest(y)==manifest[f]['ff_sha'],'audio')
            yield f,x,y,list(rows)
def process(f,x,y,obs,eng,fast,full):
    G=np.full(len(x),c.GAIN,'<i4');depths=c.DEPTHS
    def render(v,o,k,st=ZERO,mask=None):return eng.run(v,G[:len(v)],k,o,st,mask,hi=True)
    _,windows,_,_=selections(x,y)
    ensure(windows==[[int(a['start']),int(a['start'])+int(a['n'])] for a in obs],'events')
    checkpoints={k:old_cache(render,x,windows,k)[1] for k in depths}
    last=0;delta=ZERO;recs=[];contexts=[]
    for i,(a,b) in enumerate(windows):
        j=b-4;entries={};local={}
        for k in depths:
            st=checkpoints[k][i,0]
            entries[k]=render(y[a:j],a,k,st)[1] if a<j else st
            local[k]=render(y[j:b],j,k,entries[k])[1]
        ctx=j,checkpoints[16][i,1],local[16],y[j:b].astype('i8')*c.GAIN,entries
        start=now()
        other=shifted(entries,advance(delta,j-last))
        delta=next_delta(delta,b-last,local[16],checkpoints[16][i,1]);last=b
        elapsed=now()-start
        if i==0 or i==len(windows)-1:contexts.append((i,a,b,delta,ctx,local))
        fast.reference(other);full.reference(other)
        comp=''
        if i in (0,len(windows)-1):
            plan=full.plan(*ctx);ensure(fast.plan(*ctx)==plan,'init')
            durations=[]
            for _ in range(3):
                t=now();ref=full.plan(*ctx);durations.append(now()-t);ensure(ref==plan,'non-deterministic')
            comp=int(median(durations))
        steps=[]
        for _ in range(3):
            t=now();res=fast.plan(*ctx);steps.append(now()-t)
            ensure(digest(struct.pack('<8I',*(res.get(j,0) for j in range(8))))==obs[i]['mask_sha'],'wrong forward')
        recs.append(dict(file=f,start=a,n=b-a,transfer_ns=elapsed,first_ns=steps[0],second_ns=steps[1],
            third_ns=steps[2],fast_ns=int(median(steps)),full_ns=comp,mask_sha=obs[i]['mask_sha']))
    # Second experiment: apply only first and last selected patches. These anchors
    # were computed from original audio, not from the dense campaign.
    if len(contexts)<2:return recs,None
    _,_,end,delta,_,st0=contexts[0];idx,start,b,_,ctx,_=contexts[-1]
    j=ctx[0];GAP=start-end
    if GAP<=0:return recs,None
    def skip():return shifted(ctx[-1],advance(delta,j-end))
    def walk():
        states={}
        for k in depths:
            st=render(x[end:start],end,k,st0[k])[1]
            states[k]=tuple(render(y[start:j],start,k,st)[1]) if start<j else tuple(st)
        return states
    truth=walk();ensure(skip()==truth,'sparse gap')
    ref=full.reference(truth).plan(*ctx)
    result=dict(file=f,gap=GAP,first_end=end,last_start=start,frames_to_four=j-end)
    # Same solver and inputs. Only reconstruction of the second context differs.
    elapsed={k:[] for k in ['skip','walk']}
    for i in range(10):
        for tag,fn in [('skip',skip),('walk',walk)][::1 if i%2==0 else -1]:
            t=now();m=fast.reference(fn()).plan(*ctx);dt=now()-t
            ensure(m==ref,'sparse plan')
            if i:elapsed[tag].append(dt)
    for tag,v in elapsed.items():
        result[tag+'_ns']=int(median(v));result[tag+'_timings']=';'.join(map(str,v))
    return recs,result
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ('engine','dll','fast','c','d','e','sqam','out'):p.add_argument(key,type=Path)
    p.add_argument('--data',type=Path,default=Path(__file__).resolve().parent.parent/'数据')
    args=p.parse_args();other=args.out.with_name('sparse.csv')
    ensure(digest(args.sqam.read_bytes())==ID and not args.out.exists() and not other.exists(),'archive/output')
    eng=Engine(args.engine);fast=Query(args.fast);full=Dual(args.dll);rows=[];gaps=[]
    with tempfile.TemporaryDirectory() as d:
        for f,x,y,obs in cases(args,Path(d)):
            rr,g=process(f,x,y,obs,eng,fast,full)
            rows.extend(rr)
            if g:gaps.append(g)
            print(f,len(rr),len(rows),flush=True)
    expected=[(q['file'],q['start']) for loc in (args.data,args.data/'标测') for q in read_csv(loc/'dual.csv')]
    ensure([(r['file'],str(r['start'])) for r in rows]==expected,'coverage')
    write(args.out,rows);write(other,gaps)
