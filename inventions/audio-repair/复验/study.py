"""Reproduce all rows. See 复验说明. No files overwritten outside output dir."""
import argparse
from bench import *
from four import load_cert,plan4,transfer,residuals,group,V,table
def controls(n,origin,old,ordinary):
    ps={k:{} for k in ('pair','merged','packed','bands','greedy','four')}
    for c,(r,t0) in enumerate(residuals(old,ordinary)):
        for name in ps:
            m={'pair':2,'merged':4,'packed':8,'bands':8,'greedy':4,'four':4}[name]
            off=n-m
            a=tuple(digit(origin,off+i,c) for i in range(m))
            t=(t0+(m-4)*r)%S
            if name=='pair':
                b=((a[0]+r-t)%S,(a[1]+t)%S)
            elif name in ('greedy','four'):
                b=transfer(a,r,t,greedy=name=='greedy')
                if name=='four':ensure(transfer(b,r,t,True)==a,'inverse')
            else:
                if name=='bands':
                    ids=[int(k>=15)+int(k>=19)+int(k>=23) for k in range(24)]
                    slots=[(2*j,2*j+1) for j in ids]
                else:slots=layout(m,kind='one_top' if name=='merged' else 'packed')
                _,z=transform(r,t,slots,dict(enumerate(a)))
                b=tuple(z[i] for i in range(m))
            for i,(v,u) in enumerate(zip(a,b)):
                if v!=u:ps[name][2*(off+i)+c]=v^u
    ensure(ps['four']==plan4(n,origin,old,ordinary),'plan interface')
    return ps
def sha(x):return sha256(x.tobytes()).hexdigest()
def audit(eng,name,case,x,g,start,n,edited,levels,hi=False,full=False):
    pad=max(8-n,0);pos=start-pad;total=n+pad
    begin=0 if full else pos-4096
    finish=len(x) if full else start+n+48000
    ensure(0<=begin<pos and finish<=len(x),'range')
    L=pos-begin;end=L+total
    X=x[begin:finish];Y=X.copy();Y[end-n:end]=edited
    G=np.full(len(X),g,'<i4');H=G.copy();H[end-n:end]=levels
    def run(a,b,depth,orig,z=(0,0,0,0),p=None):return eng.run(a,b,depth,orig,z,p,hi=hi)
    result=dict(file=name,case=case,start=start,n=n,hi=int(hi),from_zero=int(full),tail=len(X)-end,
                old_sha=sha(X[end-n:end]),new_sha=sha(Y[end-n:end]),levels_sha=sha(H[end-n:end]))
    if not (np.any(G!=H) or np.any(X!=Y)):
        result['status']='no_edit';return [result]
    result['status']='ok'
    W=slice(L,end)
    states={}
    for depth in DEPTHS:
        _,entry=run(X[:L],G[:L],depth,begin)
        _,base=run(X[W],G[W],depth,pos,entry)
        _,ordinary=run(Y[W],H[W],depth,pos,entry)
        states[depth]=(entry,base,ordinary)
    ps=controls(total,pos,*states[16][1:])
    if not hi:
        ensure(ps['packed']==schedule(X[W],G[W],H[W],pos),'legacy mask')
    # Independent dot products, signed 64-bit multiplication before Python sums.
    for c,(r,t0) in enumerate(residuals(*states[16][1:])):
        diff=X[W,c].astype('i8')*G[W]-Y[W,c].astype('i8')*H[W]
        ensure(r==sum(map(int,diff))%S and t0==sum((i-total+4)*int(v) for i,v in enumerate(diff))%S,'moments')
    rows=[]
    for depth in DEPTHS:
        q=1<<(40-depth)
        y0,s0=run(X,G,depth,begin);yr,sr=run(Y,H,depth,begin)
        entry,base,ordinary=states[depth]
        prep=dict(result,depth=depth,plain_tail=int(np.count_nonzero(y0[end:]!=yr[end:])),
                  old_end=str(base),ordinary_end=str(ordinary),ordinary_open=int(ordinary!=base))
        for kind,p in ps.items():
            y,st=run(Y[W],H[W],depth,pos,entry,p)
            ensure(st==base,(name,case,kind,'state'))
            k=peak(p,pos,q)
            if kind in ('packed','bands'):ensure(k*2<=q,'8 limit')
            if kind in ('four','greedy'):ensure(5*k<=2*(q-1),'4 limit')
            span=max([0]+[total-i//2 for i in p])
            d=y.astype('i8')-yr[W]
            after=''
            cert=''
            if kind=='four':
                cont,sc=run(Y,H,depth,begin,p={2*L+i:v for i,v in p.items()})
                ensure(sc==s0 and np.array_equal(cont[:L],y0[:L]) and np.array_equal(cont[W],y)
                       and np.array_equal(cont[end:],y0[end:]),'full splice')
                ensure(span<=4 and not np.any(d[:-4]),'four support')
                cert=sha(cont)
                after=int(np.count_nonzero(cont[end:]!=y0[end:]))
            rows.append(dict(prep,method=kind,frames=len(set(i//2 for i in p)),span=span,peak=k,
                  above_half=int(k*2>q),above_40=int(5*k>2*(q-1)),ratio=k/q,
                  changes=int(np.count_nonzero(d)),sse=int(np.sum(d*d)),worst=int(np.max(abs(d))),
                  outside_pcm=int(np.count_nonzero(d[:pad])),outside_mask=int(span>n),end_state=str(st),
                  tail_changes=after,continuous_sha=cert,mask=json.dumps(sorted(p.items()),separators=(',',':'))))
    return rows
def write(path,rows):
    if not rows:raise ValueError('no rows')
    keys=list(dict.fromkeys(k for row in rows for k in row))
    tmp=path.with_suffix('.tmp')
    with tmp.open('w',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,keys);w.writeheader();w.writerows(rows)
    tmp.replace(path)
def curves(eng,dirs,out,whole=False):
    rows=[]
    for d in dirs:
        for f in sorted(d.glob('*.pcm')):
            x=np.fromfile(f,'<i2').reshape(-1,2)
            for case,n in enumerate((1024,2048,4800)):
                st=len(x)*(case+1)//5
                rows.extend(audit(eng,f.stem,case,x,G0,st,n,x[st:st+n],sample(x,st,n),full=whole and case==1))
            print(f.stem,len(rows),flush=True)
    write(out,rows)
def ff24(f):
    cmd=['ffmpeg','-v','error','-nostdin','-i',str(f),'-map','0:a:0','-t','6','-ac','2','-ar','48000','-f','s32le','-']
    x=np.frombuffer(subprocess.check_output(cmd),'<i4').reshape(-1,2)>>8
    cmd2=['ffmpeg','-v','error','-nostdin','-f','s32le','-ar','48000','-ac','2','-i','-',
          '-af','adeclick=method=save','-f','f64le','-']
    y=np.frombuffer(subprocess.check_output(cmd2,input=(x<<8).tobytes()),'<f8').reshape(-1,2)
    ensure(len(y)>=len(x) and np.isfinite(y).all(),('declick conversion',len(x),len(y)))
    v=np.rint(y[:len(x)]*8388608)
    return x,np.clip(v,-8388608,8388607).astype('<i4'),len(y),int(np.sum((v<-8388608)|(v>8388607)))
def ranges(x,y):
    diff=np.any(x!=y,axis=1).astype('i1')
    starts=np.flatnonzero(np.diff(diff,prepend=0)==1)
    ends=np.flatnonzero(np.diff(diff,append=0)==-1)+1
    return [(int(a),int(b-a)) for a,b in zip(starts,ends)]
def clicks(eng,folder,out,summary):
    rows=[];stats=[]
    for f in sorted(folder.iterdir()):
        if f.suffix.lower() not in ('.wav','.flac'):continue
        x,y,size,clips=ff24(f)
        info=dict(file=f.stem,frames=len(x),ff_frames=size,clips=clips,src_sha=sha(x),ff_sha=sha(y))
        events=ranges(x,y)
        for cat,lo,up in [('short',1,3),('exact',4,7),('long',8,len(x))]:
            allruns=[(st,n) for st,n in events if lo<=n<=up]
            valid=[(st,n) for st,n in allruns if st>=4096+max(0,8-n) and st+n+48000<=len(x)]
            info[cat+'_all']=len(allruns);info[cat+'_eligible']=len(valid)
            if valid:
                st,n=valid[0]
                rows.extend(audit(eng,f.stem,cat,x,57345,st,n,y[st:st+n],57345,True))
        print(f.name,{k:v for k,v in info.items() if k.endswith('eligible')},flush=True)
        stats.append(info)
    write(summary,stats)
    if rows:write(out,rows)
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('mode',choices=['new','old','click'])
    ap.add_argument('dll');ap.add_argument('out',type=Path);ap.add_argument('dirs',nargs='+',type=Path)
    a=ap.parse_args();eng=Engine(a.dll);load_cert(Path(__file__).with_name('pairs.bin'))
    a.out.mkdir(exist_ok=True,parents=True)
    if a.mode=='click':clicks(eng,a.dirs[0],a.out/'click.csv',a.out/'events.csv')
    else:curves(eng,a.dirs,a.out/(a.mode+'.csv'),a.mode=='new')
