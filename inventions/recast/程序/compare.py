from endpoint import *
from pulse import studies
L=ct.CDLL(str(P/'scalar.dll'))
L.encode.argtypes=[I,S,S,V,V]
L.fast.argtypes=[I,S,S,S,S,I,S,S,V,V,I]
def scalar(go,B,C,k,seed,rot):
 n=len(B);must(0<n<=16384 and n==len(C))
 if rot:
  ab=assign(B,C)
  if not ab:return scalar(go,B,C,k,seed,False)
  A,D,_=ab
 else:
  a=ct.create_string_buffer(n);d=ct.create_string_buffer(n)
  must(L.encode(n,B,C,a,d)==1);A=a.raw;D=d.raw
 p=go(A[:k],A[k:]);q=go(D[:k],D[k:]);must(len(p)==len(q))
 v=np.zeros(n,np.uint32);fix=ct.c_uint()
 num=L.fast(n,B,C,A,D,len(p),p,q,v.ctypes.data,ct.byref(fix),int(rot));must(num>=0)
 return zlib.crc32(p,seed)^fix.value,v,num
def measure(row):
 tag,(x,y,m,c,f),meta=row
 with (root/x['image']).open('rb',buffering=0)as w:
  md=verify_manifest(w,x,m)
  raw=physical(w,x['runs'],0,c);mid=physical(w,x['runs'],c+512,f);post=physical(w,x['runs'],f+512,x['size'])
 _,B,C,k,seed,want,F=geometry(raw,mid,post,plain(extract(y)),meta)
 q1,q2=meta['q'];k,t,v=meta['grid'];ctx=next(contexts(raw,[len(raw)]))[1]
 p,H,h,m=ctx;s,h2,a=midstream(mid,q1,h)
 h1,hb=handler(raw,ctx,mid,q1,a)
 go=engine(H,prepare(mid,q1,h1),prepare(post[:-8],q2,hb),t,int.from_bytes(post[-4:],'little')-m-k-t-v)
 base,V,info=oriented(go,B,C,k,seed)
 fns=[lambda:scalar(go,B,C,k,seed,False),lambda:scalar(go,B,C,k,seed,True)]
 counts=[]
 for fn in fns:
  z,g,j=fn();must(z==base and np.array_equal(g,V));counts.append(j)
 # Include the same lookup and enumeration step in both full inner kernels.
 timers=[[],[]];expected=F()
 for r in range(12):
  for j in (r%2,1-r%2):
   t0=time.perf_counter();z,g,_=fns[j]();rr=matches(B,C,k,want,z,g);timers[j].append(time.perf_counter()-t0)
   must(rr==expected)
 return dict(tag=tag,sha=x['sha256'],offsets=[c,f],extra=counts,times=timers,median=[statistics.median(a)for a in timers])
if __name__=='__main__':
 with open(sys.argv[1],'x')as w:
  for it in studies():print(json.dumps(measure(it)),file=w,flush=True)
