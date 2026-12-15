"""Ablate local gate, stream gate, or stream price one at a time. No change to production DLLs.
python mixed.py oracle.dll C_audio D_audio E_audio SQAM.zip mixed.csv --jobs 3
"""
from fasttest import *
from functools import lru_cache
from dualtest import loss
import subprocess,shutil
ROOT=Path(__file__).resolve().parent
def compile_variants(folder):
    for f in ('cascade','guard','rapid','lazy'):
        shutil.copyfile(ROOT/(f+'.cpp'),folder/(f+'.cpp'))
    text=(ROOT/'dualfast.cpp').read_text('utf8')
    for name,mark,new in [('no_stream','if(other.ss>','if(false && (other.ss>'),
                          ('no_local','if(cur.ss>','if(false && (cur.ss>'),
                          ('one_cost','cost+=cur.ss+other.ss','cost+=cur.ss')]:
        ensure(text.count(mark)==1,mark)
        s=text.replace(mark,new)
        if name!='one_cost':
            s='\n'.join(l.replace('){cost=F;break;',')){cost=F;break;') if new in l else l for l in s.splitlines())
        (folder/(name+'.cpp')).write_text(s,'utf8')
        subprocess.run(['g++','-std=c++17','-static','-shared','-O3','-save-temps=obj',name+'.cpp','-o',name+'.dll'],cwd=folder,check=True)
@lru_cache(1)
def setup2(dll,folder):
    return Engine(dll),{k:Query(folder/(k+'.dll')) for k in ['no_stream','no_local','one_cost']}
def work2(job):
    f,x,y,obs,dll,folder=job;eng,solvers=setup2(dll,folder)
    G=np.full(len(x),c.GAIN,'<i4')
    def render(v,o,k,st=ZERO,mask=None):return eng.run(v,G[:len(v)],k,o,st,mask,hi=True)
    _,windows,_,_=selections(x,y)
    ensure(windows==[[int(a['start']),int(a['start'])+int(a['n'])] for a in obs],'events')
    chk={k:old_cache(render,x,windows,k)[1] for k in c.DEPTHS}
    edited=x.copy()
    for a,b in windows:edited[a:b]=y[a:b]
    stream={k:render(edited,0,k)[0] for k in c.DEPTHS}
    last=0;delta=ZERO;rows=[]
    for i,(a,b) in enumerate(windows):
        j=b-4;entries={};local={}
        for k in c.DEPTHS:
            st=chk[k][i,0]
            entries[k]=render(y[a:j],a,k,st)[1] if a<j else st
            local[k],z=render(y[j:b],j,k,entries[k])
            if k==16:ordinary=z
        ctx=j,chk[16][i,1],ordinary,y[j:b].astype('i8')*c.GAIN,entries
        other=shifted(entries,advance(delta,j-last))
        delta=next_delta(delta,b-last,ordinary,chk[16][i,1]);last=b
        row=dict(file=f,start=a,n=b-a)
        for name in ['fixed',*solvers]:
            p=plan4(4,*ctx[:3]) if name=='fixed' else solvers[name].reference(other).plan(*ctx)
            vals=[]
            for k in c.DEPTHS:
                z,end=render(y[j:b],j,k,entries[k],p)
                ensure(tuple(end)==tuple(chk[k][i,1]),'terminal')
                vals.append([loss(z-local[k]),loss(z-stream[k][j:b])])
            arr=np.array(vals)
            if name=='fixed':ref=arr
            for q,label in enumerate(('local','stream')):
                key=name+'_'+label+'_';r=arr[:,q]
                row[key+'sse']=int(r[:,:,0].sum())
                row[key+'bad']=int((r>ref[:,q]).any())
                if name!='no_'+label:ensure(row[key+'bad']==0,'gate')
                if name=='fixed':ensure(row[key+'sse']==int(obs[i][key+'sse']),'reference')
            if name=='one_cost':
                row['same_assignment']=int(digest(struct.pack('<8I',*(p.get(j,0) for j in range(8))))==obs[i]['mask_sha'])
        rows.append(row)
    print(f,len(rows),flush=True)
    return rows
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('engine','c','d','e','sqam','out'):p.add_argument(k,type=Path)
    p.add_argument('--data',type=Path,default=ROOT.parent/'数据');p.add_argument('--jobs',type=int,default=2)
    args=p.parse_args()
    ensure(digest(args.sqam.read_bytes())==ID and not args.out.exists(),'input/output')
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp);compile_variants(d)
        with ProcessPoolExecutor(max_workers=args.jobs) as pool:
            todo=[pool.submit(work2,(*a,args.engine,d)) for a in cases(args,d)]
            rows=[r for future in todo for r in future.result()]
        ensure(len(rows)==33928,'all')
        write(args.out,rows)
