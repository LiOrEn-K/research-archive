"""Run on local PCM from prepare.py. E.g. python bench.py folder results.csv library.dll"""
import sys,subprocess,ctypes as ct,hashlib,json,time,csv,random
from pathlib import Path
import numpy as np
from bridge import *
from flint import fmpz_mat as mat
t=time.perf_counter
class Engine:
 def __init__(self,path):
    self.lib=ct.CDLL(str(Path(path).resolve()))
    self.lib.render.argtypes=[ct.c_void_p]*2+[ct.c_int]*4+[ct.c_void_p]*2
    self.lib.bench_render.argtypes=self.lib.render.argtypes+[ct.c_int,ct.POINTER(ct.c_double)]
 def run(self,x,g,bits,origin,st=(0,0,0,0),noise=1,reps=None):
    x=np.ascontiguousarray(x,'<i2');g=np.ascontiguousarray(g,'<i4')
    z=np.array(st,dtype='<i8',copy=True)
    if x.shape!=(len(g),2) or g.shape!=(len(x),) or z.shape!=(4,):raise ValueError("shape")
    y=np.empty(x.shape,'<i4')
    args=x.ctypes.data,g.ctypes.data,len(x),bits,origin,noise,z.ctypes.data,y.ctypes.data
    if reps:
        ns=ct.c_double()
        if self.lib.bench_render(*args,reps,ct.byref(ns)):raise ValueError('timer')
        return ns.value/1e6
    status=self.lib.render(*args)
    if status:raise ValueError(('render status',status))
    return y,z.tolist()

def ffcurve(x):
    # Measure the actual linked compressor gain on a constant probe, controlled
    # by the stereo recording; also verify multiplication against real output.
    x=np.ascontiguousarray(x,'<i2')
    fx="sidechaincompress=threshold=0.00390625:ratio=4:attack=5:release=120:link=maximum:knee=1"
    graph=("[0:a]aformat=sample_fmts=dbl,asplit=4[main][probe][sc][sc2];"
        "[probe]aeval=0.5|0.5[unit];[unit][sc]"+fx+"[a];[main][sc2]"+fx+
        "[b];[a][b]amerge=inputs=2[out]")
    cmd=['ffmpeg','-v','error','-nostdin','-f','s16le','-ar','48000','-ac','2','-i','-',
        '-filter_complex',graph,'-map','[out]','-f','f64le','-']
    y=np.frombuffer(subprocess.check_output(cmd,input=x.tobytes()),'<f8').reshape(-1,4)
    if len(y)!=len(x):raise ValueError("filter length")
    k=y[:,0]*2
    if (not np.isfinite(y).all() or np.max(abs(y[:,0]-y[:,1]))>1e-12 or
        np.max(abs(y[:,2:]-x.astype(float)*k[:,None]/32768))>1e-10):raise ArithmeticError("FFmpeg")
    return np.rint(k*G0).astype('<i4')

def comparator(a,mode,guard,limit):
    try:
        b=build(a,limit=limit,guard=guard,mode=mode,steps=0,allow=True)
        return max(b['bound'])
    except ValueError:return -1

def fixed(a,h,j,charges,free=False):
    groups=regroup(a,dict(q=S,h=h,j=j),(0,None,charges),not free)
    if not any(charges):return -1
    if free and rows(mat([groupvec(a,g) for g in groups]+diagonal(S,4)).hnf())[:4]!=h:return -1
    return max(compilegroup(a,groups,S,h)[0]['bound'])

def runone(engine,x,curve,start,n,name,case,limit=32):
    src=x[start:start+n];a=table(src);guard=16;old=[G0]*n
    ramp=np.minimum(np.minimum(np.arange(n),np.arange(n)[::-1]),n//8)
    target=(G0+(curve.astype('i8')-G0)*ramp//(n//8)).tolist()
    caseid=name+':'+str(case)
    result=dict(name=name,case=case,start=start,n=n,changed=sum(u!=G0 for u in target),
        source=identity(a),curve=sha256(np.asarray(target,'<i4').tobytes()).hexdigest())
    result['limit']=limit
    if not result['changed']:
        result['status']='no_edit';return result
    now=t()
    try:
        b=build(a,limit=limit,allow=True)
    except ValueError as e:
        if 'protected' not in str(e):raise
        result['status']='no_image';return result
    result['build_ms']=round(1000*(t()-now),4)
    ub=max(b['bound']);hist=[z for z in b['history'] if 'bound' in z]
    rec=hist[0]
    r=dotrow([G0-u for u in target],a)
    ok=ub<=limit
    result.update(status='accept' if ok else 'fallback',groups=len(b['j']),bound=ub,base=rec['bound'],
        tries=len(hist),cost=rec.get('cost',''),after=rec.get('after',''),phi=str(rec.get('phi','')),
        cert_denied=0,edit_denied=0,weak_all=0)
    result['fallback64']=int(ub<=64)
    if 'cost' in rec:
        proj=abs(center(sum(k*p for k,p in zip(coords(r,b['h']),rec['phi'])),S))
        budget=limit*rec['cost']
        result.update(cert_denied=int(budget<S//2),edit_denied=int(budget<proj),projected=proj,capacity=budget)
        f=[center(sum(u*y for u,y in zip(c,rec['phi'])),S) for c in lifted(a,b['h'])]
        result['weak_all']=int(limit*sum(map(abs,f[guard:-guard]))<S//2)
    # Cross-channel unconstrained 2-frame repair (not shared multiplicative).
    i=n-guard-2
    add=[center(z,S) for c,d in [r[:2],r[2:]] for z in ((i+1)*c-d,d-i*c)]
    result.update(add_peak=max(map(abs,add)),add_over=int(max(map(abs,add))>32768*limit))
    if ok:
        validate(a,b,limit)
        now=t()
        corrected,d=control(a,b,old,target,limit=limit,guard=guard)
        result['solve_ms']=round(1000*(t()-now),4)
        result['peak']=max(map(abs,d))
        result['gain_hash']=sha256(np.array(corrected,'<i4').tobytes()).hexdigest()
        result['signal_peak']=int(np.max(np.abs((np.array(corrected,'i8')-target)[:,None]*src)))
        result['n_adjust']=sum(u!=v for u,v in zip(target,corrected))
        for shape in range(3):
            control(a,b,old,edit(n,shape),limit=limit,guard=guard)
    def specific(b0):
        c=roundtrip(a,r,b0)
        return max(map(abs,c))
    result['single_peak']=specific(b)
    result['base_peak']=specific(build(a,limit=limit,steps=0,allow=True))
    if not ok and result['single_peak']<=limit:
        # Verify the specific curve, never enable unconditional reuse from this case.
        corrected,d=control(a,b,old,target,limit=ub,guard=guard)
        if max(map(abs,d))>limit:raise ArithmeticError('single only')
        result['status']='single'
        result['peak']=max(map(abs,d))
        result['gain_hash']=sha256(np.array(corrected,'<i4').tobytes()).hexdigest()
        result['signal_peak']=int(np.max(np.abs((np.array(corrected,'i8')-target)[:,None]*src)))
        result['n_adjust']=sum(u!=v for u,v in zip(target,corrected))
        ok=True

    tail=x[start+n:start+n+48000]
    if len(tail)!=48000:raise ValueError('insufficient tail')
    prefix=x[start-4096:start]
    if len(prefix)!=4096:raise ValueError('insufficient prefix')
    whole=x[start-4096:start+n+48000]
    def gains(z):return [G0]*4096+z+[G0]*48000
    for bits in (16,20,24):
        z=str(bits)
        y0,s0=engine.run(whole,gains(old),bits,start-4096)
        raw,sr=engine.run(whole,gains(target),bits,start-4096)
        result['raw'+z]=int(np.count_nonzero(y0[-48000:]!=raw[-48000:]))
        result['rawstate'+z]=int(s0!=sr)
        if not ok:continue
        yc,sc=engine.run(whole,gains(corrected),bits,start-4096)
        _,entry=engine.run(prefix,[G0]*4096,bits,start-4096)
        yw,state=engine.run(src,corrected,bits,start,entry)
        _,expected=engine.run(src,old,bits,start,entry)
        if state!=expected or sc!=s0 or not np.array_equal(yc,np.vstack([y0[:4096],yw,y0[-48000:]])):
            raise ArithmeticError(('mismatch',caseid,bits))
        result['err'+z]=int(np.max(abs(yw-raw[4096:4096+n])))
        result['post'+z]=int(np.count_nonzero(yc[-48000:]!=y0[-48000:]))
        result['pcm'+z]=sha256(yc.tobytes()).hexdigest()
    for mode in ('point','mid','side','alternate','balance'):
        result[mode]=comparator(a,mode,guard,limit)
    for route in ('sign','free'):
        c=build(a,limit=limit,allow=True,route=route)
        result[route]=max(c['bound'])
        result[route+'_lost']=int(any(r.get('lost') for r in c['history']))
    seed=build(a,limit=limit,steps=0,allow=True)
    j=seed['j'];h=seed['h']
    result['h']=str(h)
    rng=random.Random(20261215)
    candidates=[rec['bound']]; simple=[rec['bound']]
    for _ in range(3):
        g=[[(i,rng.choice([-1,1])) for i,s in col] for col in j]
        candidates.append(max(compilegroup(a,g,S,h)[0]['bound']))
    result['random4']=min(candidates)
    # Same packet rearrangement without dual feedback: weak L/R/M/S estimates.
    modes=[[r[0]+d*r[2] for r in a] for d in [1,-1,0]]+[[r[2] for r in a]]
    for f in sorted(modes,key=lambda f:sum(map(abs,f)))[:3]:
        u=fixed(a,h,j,f)
        if u>=0:simple.append(u)
    result['fixed4']=min(simple)
    # A direct 4-control modular inverse if the parity rank is four.
    z=[]
    for parity in (0,1):
        seen=set()
        for ix in range(guard+parity,n-guard,2):
            pair=(a[ix][0]%2,a[ix][2]%2)
            if any(pair) and pair not in seen:
                seen.add(pair);z.append(ix)
                if len(seen)==2:break
    if len(z)==4:
        sparse=compilegroup(a,[[(i,1)] for i in z],S,diagonal(1,4))[0]
        result['four_peak']=specific(sparse)
    else:result['four_peak']=-1
    return result

def batch(eng,folder,out):
    logs=[]
    for file in sorted(Path(folder).glob('*.pcm')):
        x=np.fromfile(file,'<i2').reshape(-1,2)
        for k,n in enumerate((1024,2048,4800)):
            start=len(x)*(k+1)//5
            curve=ffcurve(x[start-24000:start+n])
            sig=curve[-n:]
            r=runone(eng,x,sig,start,n,file.stem,k)
            logs.append(r);print(file.stem,n,r['status'],r.get('bound'),flush=True)
    if not logs:raise ValueError('no input files')
    keys=list(dict.fromkeys(k for x in logs for k in x))
    with Path(out).open('w',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,keys);w.writeheader();w.writerows(logs)

if __name__=='__main__':
    batch(Engine(sys.argv[3]),sys.argv[1],sys.argv[2])
