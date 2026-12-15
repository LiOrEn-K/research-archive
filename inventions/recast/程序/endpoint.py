"""Endpoint-orientated byte lanes, stock zlib, block-aligned bit continuations."""
from duplex import *
dll=ct.CDLL(str(P/'endpoint.dll'))
dll.orient.argtypes=[I,S,S,V,V,V]
dll.reverse_events.argtypes=[I,S,S,S,S,I,S,S,V,V]
dll.lane.argtypes=[S,I,I,I,S,I,V,I,I]
dll.engine.restype=S
def prepare(data,q,h):
 a,w=h;rem=(w-q)%8
 bits=a|((int.from_bytes(data,'little')>>q)<<w)
 return (bits>>rem).to_bytes((len(data)*8-q+w-rem)//8,'little'),rem,bits&((1<<rem)-1)
def runlane(x,h,n,full):
 data,r,w=x
 must(0<n<=MAX and len(h)<=32768)
 out=ct.create_string_buffer(n+1)
 must(dll.lane(data,len(data),r,w,h,len(h),out,n,int(full))==1)
 return out.raw[:n]
def engine(h,ms,fs,t,count):
 def go(a,b):
  u=(h+a)[-32768:]
  v=runlane(ms,u,t,False)
  return a+v+b+runlane(fs,(u+v+b)[-32768:],count,True)
 return go
def assign(B,C):
 n=len(B);must(n==len(C)and 0<n<=16384)
 a=ct.create_string_buffer(n);d=ct.create_string_buffer(n);stats=(I*5)()
 status=dll.orient(n,B,C,a,d,stats)
 must(status>=0)
 if status:return a.raw,d.raw,list(stats)
def oriented(go,B,C,k,seed):
 design=assign(B,C)
 if not design:
  base,v,stats=potentials(go,B,C,k,seed)
  return base,v,dict(fallback=True,metrics=stats)
 A,D,m=design
 p=go(A[:k],A[k:]);q=go(D[:k],D[k:])
 must(len(p)==len(q))
 v=np.zeros(len(B),np.uint32);fix=ct.c_uint()
 obs=dll.reverse_events(len(B),B,C,A,D,len(p),p,q,v.ctypes.data,ct.byref(fix))
 must(obs>=0)
 return zlib.crc32(p,seed)^fix.value,v,dict(fallback=False,lower=m[0],direct=m[1],reroute=m[2],depth=m[3],flips=m[4],changed=obs,rebase=fix.value)
def audit(item,reps):
 tag,(x,y,manifest,c,f),meta=item
 d=plain(extract(y))
 with (root/x['image']).open('rb',buffering=0)as w:
  md=verify_manifest(w,x,manifest)
  raw=physical(w,x['runs'],0,c);mid=physical(w,x['runs'],c+512,f);post=physical(w,x['runs'],f+512,x['size'])
  _,B,C,k,seed,want,F=geometry(raw,mid,post,d,meta)
  q1,q2=meta['q'];k,t,v=meta['grid']
  ctx=next(contexts(raw,[len(raw)]))[1]
  p,H,h,m=ctx;s,h2,a=midstream(mid,q1,h)
  h1,hb=handler(raw,ctx,mid,q1,a)
  go=engine(H,prepare(mid,q1,h1),prepare(post[:-8],q2,hb),t,int.from_bytes(post[-4:],'little')-m-k-t-v)
  base,V,info=oriented(go,B,C,k,seed)
  exact=matches(B,C,k,want,base,V)
  must(exact==F()and tuple(meta['cut'])in exact)
  for st in (0,1):
   b,data,metrics=potentials(go,B,C,k,seed,st)
   must(base==b and np.array_equal(data,V))
  i,j=meta['cut'];u=C[:i]+B[i:k];o=C[k:k+j]+B[k+j:];stream=go(u,o)
  must(zlib.crc32(stream,seed)==want)
  pa=getpatch(raw,ctx,u,stream[k:k+320],q1,mid);must(pa is not None)
  pref=raw+pa+mid
  pb=getpatch(pref,next(contexts(pref,[len(pref)]))[1],o,stream[k+t+v:k+t+v+320],q2,post)
  must(pb is not None)
  recovered=pref+pb+post
  must(hashlib.md5(recovered).hexdigest()==md and recovered==physical(w,x['runs'],0,x['size']))
 timers=[[],[],[],[]]
 methods=[lambda:oriented(go,B,C,k,seed),lambda:potentials(go,B,C,k,seed),lambda:potentials(go,B,C,k,seed,1),F]
 for h in range(reps):
  for i in [(j+h)%4 for j in range(4)]:
   t0=time.perf_counter();methods[i]();timers[i].append(time.perf_counter()-t0)
 return dict(tag=tag,sha=x['sha256'],file=x['path'],cuts=[c,f],matches=len(exact),events=sum(a!=b for a,b in zip(B,C)),n=len(B),info=info,timing=[statistics.median(t)for t in timers],elapsed=timers)
def tests():
 # Later stored blocks need true byte alignment.
 s=bytes.fromhex('3ae108080300fcff78797a')
 must(zlib.decompress(s,-15)==bytes([200])+b'Axyz')
 must(runlane(prepare(s[1:],4,(2,3)),bytes([200]),4,True)==b'Axyz')
 for n in [1,254,255,256,510,511,1800]:
  B=b'a'*n;C=b'b'*n
  must(bool(assign(B,C))==(n<=510))
  g=lambda a,b:a+b+a+b
  base,v,st=oriented(g,B,C,n//2,0);must(base==zlib.crc32(B+B))
  for j in range(0,n+1,max(1,n//12)):
   u=C[:j]+B[j:];must(zlib.crc32(u+u)==int(np.bitwise_xor.reduce(v[:j],initial=base)))
 print('zlib',dll.engine(),'stored, orientation, overload and fallback valid')
if __name__=='__main__':
 from pulse import studies
 tests()
 with open(sys.argv[1],'x',encoding='utf8')as w:
  for item in studies():
   print(json.dumps(audit(item,9),ensure_ascii=False),file=w,flush=True)