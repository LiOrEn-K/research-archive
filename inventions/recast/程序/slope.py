"""One deletion of unknown length; no access to original missing bytes."""
from fresh import *
from lens import lib as parse
import statistics
core=ct.CDLL(str(P/'slope.dll')).sweep_cut
core.argtypes=[I,I,S,I,V,S,I,ct.c_uint,ct.c_uint,V,I]
def contexts_for_cut(before,after,d,ctx):
 if ctx is None:return
 p,H,h,m=ctx
 prefix=zlib.decompressobj(31).decompress(before,MAX+1);must(len(prefix)==m)
 seed=zlib.crc32(prefix);crc=int.from_bytes(after[-8:-4],'little')
 budget=int.from_bytes(after[-4:],'little')-m
 lit=bytes(h[0].enc.get(i,(0,0))[1]for i in range(288))
 dis=bytes(h[1].enc.get(i,(0,0))[1]for i in range(32))
 for l in anchor(H,d):
  for q,n,r in itertools.islice(phases(after,ctx,d,l),48):
   if r-l-n<1:continue
   t=budget-n
   if not 1<=t<=4194304:continue
   s=np.empty(t,np.int32)
   if parse.suffix(after[:-8],len(after)-8,q,int(h[2]),lit,dis,budget,s.ctypes.data,t)!=t:continue
   if s.min()< -len(H)-n:continue
   yield q,l,d[l:r],n,H,s,seed,crc
def kernel(data,mode):
 q,l,source,n,H,s,seed,crc=data;delta=len(source)-n
 must(s.flags.c_contiguous and s.dtype==np.int32)
 out=np.empty(n+1,np.int32)
 k=core(n,delta,source,len(s),s.ctypes.data,H,len(H),seed,crc,out.ctypes.data,mode)
 must(0<=k<=n+1)
 return out[:k].tolist()
def run(before,after,d):
 ctx=next(contexts(before,[len(before)]))[1];seen=set()
 for data in contexts_for_cut(before,after,d,ctx):
  q,l,source,n,H,s,seed,crc=data
  for i in kernel(data,2):
   if (q,l,len(source),i)in seen:continue
   seen.add((q,l,len(source),i))
   delta=len(source)-n
   part=source[:i]+source[i+delta:]
   tail=s.astype('u1');mask=s<0;tail[mask]=np.frombuffer(H+part,'u1')[s[mask]]
   must(zlib.crc32(tail,zlib.crc32(part,seed))==crc)
   patch=replay(before,after,ctx,part,tail[:320].tobytes(),q)
   if patch:yield patch,dict(q=q,l=l,n=n,remove=delta,cut=i,tail=len(s))
def test(item):
 x,y,m,positions_=item
 d=plain(extract(y));ans=[]
 with (root/x['image']).open('rb',buffering=0)as w:
  md=verify_manifest(w,x,m)
  for c in positions_:
   b=physical(w,x['runs'],0,c);a=physical(w,x['runs'],c+512,x['size'])
   t=time.perf_counter()
   results=list(run(b,a,d))
   dt=time.perf_counter()-t
   original=physical(w,x['runs'],c,c+512);must(hd(b+original+a)==x['sha256'])
   for patch,z in results:
    ok=hashlib.md5(b+patch+a).hexdigest()==md
    must(ok==(patch==original));z['exact']=ok
   ans.append(dict(c=c,hits=[v for _,v in results],secs=dt))
 return dict(sha=x['sha256'],path=x['path'],trials=ans)
def time_cases(x,y,ms,po,ans):
 d=plain(extract(y))
 with (root/x['image']).open('rb',buffering=0)as w:
  for row in ans['trials']:
   c=row['c']
   for hit in row['hits']:
    if not hit['exact']:continue
    b=physical(w,x['runs'],0,c);a=physical(w,x['runs'],c+512,x['size'])
    ctx=next(contexts(b,[len(b)]))[1]
    data=next(u for u in contexts_for_cut(b,a,d,ctx)if u[:2]==(hit['q'],hit['l'])and len(u[2])-u[3]==hit['remove'])
    tries=[kernel(data,j)for j in range(3)]
    must(tries[0]==tries[1]==tries[2]and hit['cut']in tries[0])
    obs=[[],[],[]]
    for r in range(15):
     for j in [(k+r)%3 for k in range(3)]:
      t=time.perf_counter_ns();trial=kernel(data,j);obs[j].append(time.perf_counter_ns()-t);must(trial==tries[0])
    hit.update(ns=obs,median_ns=[statistics.median(v)for v in obs],admitted=tries[0])
if __name__=='__main__':
 items=list(dataset())
 with concurrent.futures.ProcessPoolExecutor(5) as pool:res=list(pool.map(test,items))
 with open(sys.argv[1],'x',encoding='utf8')as w:
  for task,r in zip(items,res):
   time_cases(*task,r)
   print(json.dumps(r,ensure_ascii=False),file=w,flush=True)