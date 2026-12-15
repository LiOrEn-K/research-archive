"""Remove one criterion at a time in temporary copies, recompile and compare.
ONLY uses the 4..7-frame 48 kHz repair selections, never the protected library.
python ablation.py engine.dll audio dataDir file.csv [jobs]
"""
from pathlib import Path
from tempfile import TemporaryDirectory
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from struct import pack
from functools import lru_cache
import subprocess,numpy as np,csv,sys
from cascade import Cascade
from study import write,ensure,plan4
import census as c
def build(out):
    root=Path(__file__).parent
    for name in ['guard.cpp','rapid.cpp']:
        (out/name).write_bytes((root/name).read_bytes())
    code=(root/'cascade.cpp').read_text('utf8')
    for gate,tag in [('ss','sse'),('count','count'),('pk','peak')]:
        old='cur.'+gate+'>lim[k].'+gate
        ensure(code.count(old)==1,'version')
        (out/'tmp.cpp').write_text(code.replace(old,'false'),'utf8')
        subprocess.run(['g++','-O3','-std=c++17','-shared','-static','tmp.cpp','-o',tag+'.dll'],cwd=out,check=True)
    subprocess.run(['g++','-O3','-std=c++17','-shared','-static','-x','c++','-','-o','safe.dll'],
                   cwd=out,input=code.encode('utf8'),check=True)
@lru_cache(None)
def boot(path,render):
    return c.Engine(render),{m:Cascade(path/(m+'.dll')) for m in ('safe','sse','peak','count')}
def filework(job):
    path,renderer,src,expected,reference=job
    e,alg=boot(path,renderer)
    X,Y,*_=c.decode(src)
    ensure(sha256(X.tobytes()).hexdigest()==expected['src_sha'] and sha256(Y.tobytes()).hexdigest()==expected['ff_sha'],'audio')
    G=np.full(c.CUT,57345,'i4');out=[]
    _,ranges=c.events(X,Y)
    ensure(len(ranges)==len(reference),'windows')
    for s,t in ranges:
        x=X[t-c.CUT:t];y=x.copy();y[s-t:]=Y[s:t];pos=t-4
        def run(v,b,o,h=(0,0,0,0),m=None):return e.run(v,G[:len(v)],b,o,h,m,hi=True)
        entry={b:run(y[:-4],b,t-c.CUT)[1] for b in c.DEPTHS}
        old={b:run(x,b,t-c.CUT)[1] for b in c.DEPTHS}
        plain={b:run(y[-4:],b,pos,entry[b]) for b in c.DEPTHS}
        ctx=pos,old[16],plain[16][1],y[-4:].astype('i8')*57345,entry
        base=plan4(4,*ctx[:3])
        def scores(p):
            mat=[]
            for b in c.DEPTHS:
                z,st=run(y[-4:],b,pos,entry[b],p);ensure(st==old[b],'closure')
                d=np.abs(z.astype('i8')-plain[b][0])
                mat.extend(np.stack([(d*d).sum(0),d.max(0),(d!=0).sum(0)],axis=1))
            return np.array(mat)
        ref=scores(base)
        data=dict(file=src.stem,start=s,n=t-s)
        for k,model in alg.items():
            p=model.plan(*ctx)
            if k=='safe':ensure(sha256(pack('<8I',*[p.get(i,0) for i in range(8)])).hexdigest()==reference[s],'match safe')
            test=scores(p)
            delta=(test>ref).any(0)
            for j,metric in enumerate(('sse','peak','count')):
                if k!=metric:ensure(not delta[j],'protected metrics')
            data[k+'_regress']=int(delta.any())
            data[k+'_total']=int(test[:,0].sum())
        out.append(data)
    print(src.name,len(out),flush=True)
    return out
if __name__=='__main__':
    renderer=sys.argv[1];audio,data,out=map(Path,sys.argv[2:5])
    if out.exists():raise FileExistsError(out)
    events={a['file']:a for a in csv.DictReader((data/'events.csv').open())}
    refs={f:{} for f in events}
    for a in csv.DictReader((data/'safe_all.csv').open()):refs[a['file']][int(a['start'])]=a['mask_sha']
    with TemporaryDirectory() as folder:
        path=Path(folder);build(path)
        args=[(path,renderer,f,events[f.stem],refs[f.stem]) for f in sorted(audio.iterdir()) if f.stem in events]
        with ProcessPoolExecutor(max_workers=int(sys.argv[5]) if len(sys.argv)>5 else 2) as pool:
            rows=[r for group in pool.map(filework,args) for r in group]
        write(out,rows)
