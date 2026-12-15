from bench import *
from statistics import median
def timing(e,file):
    x=np.fromfile(file,'<i2').reshape(-1,2)
    n=2048;start=len(x)*2//5
    target=sample(x,start,n);old=[G0]*n
    if old==target:return {'name':file.stem,'status':'no_edit'}
    g=np.full(len(x)-start,G0,'<i4');g[:n]=target
    pre=np.full(start,G0,'<i4')
    inp=x[start:start+n]
    states={};outs={};prior={}
    for bits in DEPTHS:
        _,states[bits]=e.run(x[:start],pre,bits,0)
        _,prior[bits]=e.run(inp,old,bits,start,states[bits])
        y0,s0=e.run(x[start:],np.full(len(g),G0,'<i4'),bits,start,states[bits])
        p=schedule(inp,old,target,start)
        yc,sc=e.run(x[start:],g,bits,start,states[bits],p)
        yp,sp=e.run(inp,target,bits,start,states[bits],p)
        ensure(s0==sc and prior[bits]==sp and np.array_equal(y0[n:],yc[n:]) and np.array_equal(yp,yc[:n]),'timing reference')
        outs[bits]=sha256(yc.tobytes()).hexdigest()
        del y0,yc
    # Measure ordinary downstream render from the same checkpoint vs planning + rerendering the window.
    def baseline():
        for bits in DEPTHS:e.run(x[start:],g,bits,start,states[bits])
    def incremental():
        p=schedule(inp,old,target,start)
        for bits in DEPTHS:
            _,s=e.run(inp,target,bits,start,states[bits],p)
            ensure(s==prior[bits],'terminal')
    def measure(func):
        u=t();func();return round((t()-u)*1000,5)
    baseline();incremental()
    a=[];b=[]
    for j in range(7):
        if j%2:a.append(measure(baseline));b.append(measure(incremental))
        else:b.append(measure(incremental));a.append(measure(baseline))
    return dict(name=file.stem,status='checked',start=start,frames=len(x),tail=len(g)-n,render_ms=median(a),
        patch_ms=median(b),full7=a,patch7=b,full_hash=outs)
if __name__=='__main__':
    e=Engine(sys.argv[3])
    ans=[]
    for file in sorted(Path(sys.argv[1]).glob('*.pcm')):
        r=timing(e,file);ans.append(r);print(r['name'],r.get('render_ms'),r.get('patch_ms'),flush=True)
    Path(sys.argv[2]).write_text(json.dumps(ans,indent=1),'utf8')