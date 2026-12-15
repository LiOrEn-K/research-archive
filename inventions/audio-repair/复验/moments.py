"""Direct comparator: two running moments from changed inputs instead of propagated state.
python moments.py oracle.dll C_audio D_audio E_audio SQAM.zip direct.csv
"""
from fasttest import *
def checkfile(f,x,y,obs,eng):
    G=np.full(len(x),c.GAIN,'<i4')
    def render(v,o,k,st=ZERO,mask=None):return eng.run(v,G[:len(v)],k,o,st,mask,hi=True)
    _,windows,_,_=selections(x,y)
    ensure(windows==[[int(a['start']),int(a['start'])+int(a['n'])] for a in obs],'events')
    sums=[0,0];time_sum=[0,0];diff=ZERO;last=0
    ref=x.copy()
    for a,b in windows:ref[a:b]=y[a:b]
    ctx={k:ZERO for k in c.DEPTHS};entry={k:ZERO for k in c.DEPTHS}
    def add(a,b):
        for i in range(a,b):
            for h in (0,1):
                v=(int(y[i,h])-int(x[i,h]))*c.GAIN
                sums[h]+=v;time_sum[h]+=i*v
    def direct(t):
        return tuple(((t-d)*sums[h]-time_sum[h])%(1<<24) for h in (0,1) for d in (0,1))
    for a,b in windows:
        j=b-4
        prior=direct(a);ensure(prior==advance(diff,a-last),'entrance')
        for k in c.DEPTHS:
            if last<a:
                ctx[k]=render(ref[last:a],last,k,ctx[k])[1]
                entry[k]=render(x[last:a],last,k,entry[k])[1]
        ensure(shifted(entry,prior)=={k:tuple(v) for k,v in ctx.items()},'whole entry')
        add(a,j)
        before=direct(j)
        for k in c.DEPTHS:
            real=render(ref[a:j],a,k,ctx[k])[1] if a<j else ctx[k]
            local=render(ref[a:j],a,k,entry[k])[1] if a<j else entry[k]
            original=render(x[a:j],a,k,entry[k])[1] if a<j else entry[k]
            q=1<<(40-k)
            ensure(all((int(u)+v-int(w))%q==0 for u,v,w in zip(original,before,real)),'before-four direct')
            ensure(all((int(u)+v-int(w))%q==0 for u,v,w in zip(local,advance(diff,j-last),real)),'before-four propagation')
            ctx[k]=render(ref[j:b],j,k,real)[1]
            entry[k]=render(x[j:b],j,k,original)[1]
            if k==16:diff_next=next_delta(diff,b-last,render(ref[j:b],j,k,local)[1],entry[k])
        add(j,b)
        ensure(direct(b)==diff_next,'two moments')
        ensure(shifted(entry,direct(b))=={k:tuple(v) for k,v in ctx.items()},'exit')
        diff=diff_next;last=b
    return dict(file=f,events=len(windows),frames_changed=sum(b-a for a,b in windows),states_equal=9*len(windows),
                total_l=sums[0],total_r=sums[1],moment_l=time_sum[0],moment_r=time_sum[1])
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('engine','c','d','e','sqam','out'):p.add_argument(k,type=Path)
    p.add_argument('--data',type=Path,default=Path(__file__).resolve().parent.parent/'数据')
    args=p.parse_args();eng=Engine(args.engine)
    ensure(digest(args.sqam.read_bytes())==ID and not args.out.exists(),'inputs')
    with tempfile.TemporaryDirectory() as tmp:
        rows=[]
        for task in cases(args,Path(tmp)):
            r=checkfile(*task,eng);rows.append(r);print(r['file'],r['events'],flush=True)
        ensure(len(rows)==110 and sum(r['events'] for r in rows)==33928,'coverage')
        write(args.out,rows)
