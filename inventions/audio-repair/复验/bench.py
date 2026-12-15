"""Run after prepare.py. python bench.py folder results.csv path_to_compiled_library"""
from engine import *
def ensure(cond,key):
    if not cond:raise ArithmeticError(key)
def peak(plan,k,q):
    return max([0]+[abs(((digit(k,i//2,i%2)^z)%q)-digit(k,i//2,i%2)%q) for i,z in plan.items()])
def sample(x,start,n):
    c=ffcurve(x[start-24000:start+n])[-n:]
    ramp=np.minimum(np.minimum(np.arange(n),np.arange(n)[::-1]),n//8)
    return (G0+(c.astype('i8')-G0)*ramp//(n//8)).tolist()
def runone(engine,x,start,n,name,case):
    src=x[start:start+n];old=[G0]*n
    target=sample(x,start,n)
    whole=x[start-4096:start+n+48000]
    ensure(len(whole)==4096+n+48000,'length')
    key=name+'#'+str(case)
    result=dict(name=name,case=case,start=start,n=n,changed=sum(u!=G0 for u in target),
        source=sha256(src.astype('<i4').tobytes()).hexdigest(),
        curve=sha256(np.asarray(target,'<i4').tobytes()).hexdigest())
    if not result['changed']:result['status']='no_edit';return result
    result['status']='checked'
    plans={}
    for kind in ('packed','pair','spread','one_top'):
        begin=t()
        p=schedule(src,old,target,start,kind)
        result[kind+'_ms']=round((t()-begin)*1000,5)
        result[kind+'_frames']=len(set(i//2 for i in p))
        result[kind+'_peak']=max(peak(p,start,1<<w)/(1<<w) for w in WIDTHS)
        plans[kind]=p
    result['mask']=json.dumps(sorted(plans['packed'].items()),separators=(',',':'))
    def gains(z):return [G0]*4096+z+[G0]*48000
    for bits in DEPTHS:
        q=1<<(40-bits);z=str(bits)
        y0,s0=engine.run(whole,gains(old),bits,start-4096)
        raw,sr=engine.run(whole,gains(target),bits,start-4096)
        result['raw'+z]=int(np.count_nonzero(y0[-48000:]!=raw[-48000:]))
        _,entry=engine.run(whole[:4096],[G0]*4096,bits,start-4096)
        _,expected=engine.run(src,old,bits,start,entry)
        for kind,p in plans.items():
            yw,state=engine.run(src,target,bits,start,entry,p)
            result[kind+'_diff'+z]=int(np.count_nonzero(yw!=raw[4096:4096+n]))
            result[kind+'_noise'+z]=peak(p,start,q)
            ensure(state==expected,(key,bits,kind,'state'))
            if kind!='packed':continue
            yc,sc=engine.run(whole,gains(target),bits,start-4096,plan={8192+i:v for i,v in p.items()})
            ensure(sc==s0 and np.array_equal(yc,np.vstack([y0[:4096],yw,y0[-48000:]])),(key,bits,'splice'))
            ensure(np.array_equal(yc[:4096+n-8],raw[:4096+n-8]),(key,bits,'outside support'))
            result['pcm_diff_peak'+z]=int(np.max(abs(yw-raw[4096:4096+n])))
            result['post'+z]=int(np.count_nonzero(yc[-48000:]!=y0[-48000:]))
            result['pcm'+z]=sha256(yc.tobytes()).hexdigest()
            result['state'+z]=str(state)
    return result

def batch(eng,folder,out):
    logs=[]
    for file in sorted(Path(folder).glob('*.pcm')):
        x=np.fromfile(file,'<i2').reshape(-1,2)
        for k,n in enumerate((1024,2048,4800)):
            start=len(x)*(k+1)//5
            r=runone(eng,x,start,n,file.stem,k)
            logs.append(r);print(file.stem,n,r['status'],flush=True)
    if not logs:raise ValueError('no input files')
    keys=list(dict.fromkeys(k for x in logs for k in x))
    with Path(out).open('w',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,keys);w.writeheader();w.writerows(logs)
if __name__=='__main__':batch(Engine(sys.argv[3]),sys.argv[1],sys.argv[2])
