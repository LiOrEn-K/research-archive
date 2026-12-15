"""Encode switch events themselves into a pair of ordinary byte-valued histories.
No history pointers required from zlib. No access to the true gap payload."""
from tandem import *
import statistics
libd=ct.CDLL(str(P/'duplex.dll'))
libd.palette.argtypes=[I,S,S,V,V,I]
libd.scan_events.argtypes=[I,S,S,S,S,I,S,S,V,V]
def handler(before,ctx,mid,q,keep):
 b=Bits(before)
 def pull():
  p=b.pos;last=b.get(1);kind=b.get(2)
  if kind==0:
   b.get((-b.pos)&7);n=b.get(16);must(n+b.get(16)==65535);b.pos+=8*n;return None,None
  h=(*readbook(b,kind),last)
  hdr=int.from_bytes(b.s[p>>3:(b.pos+7)>>3],'little')>>(p&7)
  return h,(hdr&((1<<(b.pos-p))-1),b.pos-p)
 while True:
  h,one=pull()
  if not h:continue
  while b.pos<ctx[0] and tokens(b,h)[0]!=256:pass
  if b.pos==ctx[0]and tablekey(h)==tablekey(ctx[2]):break
  must(b.pos<ctx[0])
 b=Bits(b'\x1f\x8b\x08'+bytes(7)+mid);b.pos+=q;two=one
 while b.pos<b.end-keep:
  if tokens(b,h)[0]==256:
   h,two=pull();must(bool(h))
 must(b.pos==b.end-keep)
 return one,two
def wrap(raw,q,header):
 a,w=header
 # Nonfinal empty blocks align the bit residue for later stored blocks.
 delta=(q-w)&7
 pad,k=(0x35ffc10000000000081e004,93)if delta&1 else (0,0)
 for _ in range(((delta-k)&7)//2):pad|=2<<k;k+=10
 a=(a<<k)|pad;w+=k
 return (a|((int.from_bytes(raw,'little')>>q)<<w)).to_bytes((w+8*len(raw)-q+7)//8,'little')
def decoder(raw,H,mid,post,q1,q2,t,keep,count):
 headers=handler(raw,next(contexts(raw,[len(raw)]))[1],mid,q1,keep)
 ms=wrap(mid,q1,headers[0]);fs=wrap(post[:-8],q2,headers[1])
 def go(a,b):
  u=(H+a)[-32768:]
  v=zlib.decompressobj(-15,zdict=u).decompress(ms,t)
  must(len(v)==t)
  tail=zlib.decompressobj(-15,zdict=(u+v+b)[-32768:])
  w=tail.decompress(fs,count+1)
  must(tail.eof and len(w)==count)
  return a+v+b+w
 return go
def lanes(B,C,style=0):
 n=len(B);must(n==len(C)and 0<n<=16384)
 a=ct.create_string_buffer(n);b=ct.create_string_buffer(n)
 spill=libd.palette(n,B,C,a,b,style);must(spill>=0)
 return a.raw,b.raw,spill
def potentials(go,B,C,k,seed,style=0):
 A,D,spill=lanes(B,C,style)
 p=go(A[:k],A[k:]);q=go(D[:k],D[k:])
 must(len(p)==len(q))
 v=np.zeros(len(B),np.uint32);fix=ct.c_uint()
 edits=libd.scan_events(len(B),B,C,A,D,len(p),p,q,v.ctypes.data,ct.byref(fix))
 must(edits>=0)
 return zlib.crc32(p,seed)^fix.value,v,(spill,edits,fix.value,len(p))
def matches(B,C,k,want,base,v):
 def track(b,c,s):
  yield 0,0
  a=0
  for i,(u,w)in enumerate(zip(b,c)):
   if u!=w:
    a^=int(s[i]);yield a,i+1
 def pair():
  index=collections.defaultdict(list)
  for y,i in track(B[:k],C[:k],v[:k]):index[y].append(i)
  for y,j in track(B[k:],C[k:],v[k:]):
   for i in index.get(want^base^y,()):yield i,j
 return sorted(pair())
def slow(go,B,C,k,seed,want):
 # Strong competitor: CRC is affine. At fixed geometry, replay A+B-1
 # distinct legal single-axis states, rather than the product.
 z=go(B[:k],B[k:]);base=zlib.crc32(z,seed)
 ind={};num=1
 for i in [0]+[j+1 for j in range(k)if B[j]!=C[j]]:
  x=base
  if i:x=zlib.crc32(go(C[:i]+B[i:k],B[k:]),seed);num+=1
  ind.setdefault(x,[]).append(i)
 rows=[]
 for j in [0]+[v+1 for v in range(len(B)-k)if B[k+v]!=C[k+v]]:
  x=base
  if j:x=zlib.crc32(go(B[:k],C[k:k+j]+B[k+j:]),seed);num+=1
  for i in ind.get(x^base^want,()):rows.append((i,j))
 return sorted(rows),num,base
def geometry(raw,mid,post,d,meta):
 ctx=next(contexts(raw,[len(raw)]))[1];p,H,h,m=ctx
 q1,q2=meta['q'];k,t,v=meta['grid'];N=k+t+v
 l=meta['source'];e,f=meta['drift'];nxt=l+k+e+t+meta['shift']
 D=d[l:l+k+e]+bytes(t)+d[nxt:nxt+v+f]
 B=d[l+e:l+k+e]+d[nxt+f:nxt+v+f];C=d[l:l+k]+d[nxt:nxt+v]
 s,h2,a=midstream(mid,q1,h);must(len(s)==t)
 prefix=zlib.decompressobj(31).decompress(raw,MAX+1);must(len(prefix)==m)
 seed=zlib.crc32(prefix)
 goal=int.from_bytes(post[-8:-4],'little')
 count=int.from_bytes(post[-4:],'little')-m-N;must(0<count<=4194304)
 go=decoder(raw,H,mid,post,q1,q2,t,a,count)
 def folded():
  w,M,*_=build(post,(p,H,h2,m),q2,N,seed)
  return sorted(joint(M,w,H,s,D,k,e)[0])
 return go,B,C,k,seed,goal,folded
def inspect(arg,meta,reps=1):
 x,y,ms,c,f=arg;d=plain(extract(y))
 with (root/x['image']).open('rb',buffering=0)as w:
  md=verify_manifest(w,x,ms)
  raw=physical(w,x['runs'],0,c);mid=physical(w,x['runs'],c+512,f);post=physical(w,x['runs'],f+512,x['size'])
  go,B,C,k,seed,want,F=geometry(raw,mid,post,d,meta)
  def probe(style):
   base,v,metrics=potentials(go,B,C,k,seed,style)
   return matches(B,C,k,want,base,v),metrics,base,v
  t0=time.perf_counter()
  rows,measure,base,vs=probe(0)
  other,met2,b2,v2=probe(1)
  must(base==b2 and rows==other==F() and np.array_equal(vs,v2))
  i,j=meta['cut'];must((i,j)in rows)
  u=C[:i]+B[i:k];v=C[k:k+j]+B[k+j:]
  data=go(u,v);must(zlib.crc32(data,seed)==want)
  # Independent replay, including arbitrary pairs off the winning pair.
  for a,b in [(0,0),(k,len(B)-k),(k//3,(len(B)-k)//2),(i,j)]:
   ca=C[:a]+B[a:k];cb=C[k:k+b]+B[k+b:]
   actual=zlib.crc32(go(ca,cb),seed)
   must(int(np.bitwise_xor.reduce(vs[:a],initial=base))^int(np.bitwise_xor.reduce(vs[k:k+b]))==actual)
  # Prove these are actual patch bytes and not just a CRC solution.
  t=meta['grid'][1];ctx=next(contexts(raw,[len(raw)]))[1]
  a=getpatch(raw,ctx,u,data[k:k+320],meta['q'][0],mid);must(a is not None)
  pre=raw+a+mid
  b=getpatch(pre,next(contexts(pre,[len(pre)]))[1],v,data[k+t+len(v):k+t+len(v)+320],meta['q'][1],post)
  must(b is not None)
  patched=pre+b+post
  must(hashlib.md5(patched).hexdigest()==md and patched==physical(w,x['runs'],0,x['size']))
 timers=[[],[],[],[]];iterators=[lambda:probe(0),lambda:probe(1),F,lambda:slow(go,B,C,k,seed,want)]
 for n in range(reps):
  for z in [(r+n)%4 for r in range(4)]:
   ts=time.perf_counter();ans=iterators[z]();timers[z].append(time.perf_counter()-ts)
   if z==3:
    control,num,crc=ans;must(control==rows and crc==base)
 return dict(path=x['path'],sha=x['sha256'],cuts=[c,f],metrics=measure,standard=met2,geometry=meta['grid'],distinct=num,solutions=len(rows),median_s=[statistics.median(t)for t in timers],times_s=timers)
