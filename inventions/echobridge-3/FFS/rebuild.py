"""Blind one-sector repair on read-only little-endian OpenBSD FFS1 images.
The fault harness changes only an in-memory bytearray and restores each sector.
No pathname, inode, reference hash or known payload length is used by solve().
"""
import zlib,struct,hashlib,re,json,sys,time
from pathlib import Path
def require(ok):
 if not ok:raise ValueError("outside scope")
def layout(d):
 a,=[struct.unpack_from('<I',d,446+16*i+8)[0]*512 for i in range(4) if d[446+16*i+4]==0xa6]
 b,f=struct.unpack_from('<II',d,a+8192+48)
 require(512<=f<=b<=65536 and not f&(f-1) and not b&(b-1))
 return a,b,f
def solve(d,p):
 a,b,f=layout(d);table=p+12*b;nd=b//4;units=b//f
 def valid(t):return 0<t and t%units==0 and a+t*f<len(d)
 def words(pos):
  require(a<=pos<=len(d)-b)
  return struct.unpack_from('<%dI'%nd,d,pos)
 def loaded(row):
  j=row.index(0) if 0 in row else len(row)
  require(j and not any(row[j:]) and all(valid(v) for v in row[:j]))
  return [a+t*f for t in row[:j]]
 w=words(table)
 # Detect the inaccessible sector from the placeholder bytes; its index is not supplied.
 i,=[i for i in range(0,nd,128) if all(t==0xffffffff for t in w[i:i+128])]
 if any(t==0 for t in w[:i]):return dict(status='past_end')
 left=a+w[i-1]*f+b if i else table+b
 right=a+w[i+128]*f if i+128<nd and w[i+128] else None
 l=[left+k*b for k in range(128)]
 r=[right-(128-k)*b for k in range(128)] if right else l
 after=loaded(w[i+128:]) if right else []
 prefix=list(range(p,table,b)) + (loaded(w[:i]) if i else [])
 def secondary(pos):
  ptrs=loaded(words(pos));out=[]
  for q in ptrs:
   out.extend(loaded(words(q)))
   require(len(out)<=len(d)//b+1)
  return out
 def roots(adj):
  try:
   seq=secondary(adj)
  except ValueError: pass
  else:
   yield seq;return
  count=0
  for k in range(a,len(d)-2*b+1,b):
   if struct.unpack_from('<I',d,k)[0]*f+a!=k+b: continue
   try:seq=secondary(k)
   except ValueError:continue
   count+=1
   if count>128:return
   yield seq
 class State:
  def __init__(self):
   self.z=zlib.decompressobj(31);self.h=hashlib.sha256();self.c=self.n=0
  def copy(self):
   o=State.__new__(State);o.z=self.z.copy();o.h=self.h.copy();o.c=self.c;o.n=self.n
   return o
  def feed(self,seq):
   for q in seq:
    require(a<=q<len(d) and (q-a)%b==0)
    chunk=d[q:q+b]
    self.n+=len(self.z.decompress(chunk));require(self.n<=1024**3)
    m=len(chunk)-len(self.z.unused_data);self.h.update(chunk[:m]);self.c+=m
    if self.z.eof:return True
   return False
 seed=State();require(not seed.feed(prefix))
 answers={};tested=0;edge=False
 def accept(t,k,seq):
  nonlocal edge
  used=seq[:(t.c+b-1)//b];require(len(set(used))==len(used))
  if k in (0,128):edge=True
  answers.setdefault(t.h.hexdigest(),(t.c,t.n,k))
 for k in range(129):
  if k>0 and l==r:break
  if k:
   try:
    if seed.feed([l[k-1]]):
     # The recovered file already ended before the right anchor; no live branch remains.
     accept(seed,128,prefix+l[:k]);break
   except (ValueError,zlib.error):break
  tested+=1
  t=State();t.feed(prefix+l[:k]);trail=r[k:]+after
  seq=prefix+l[:k]+trail
  try:
   if t.feed(trail):
    accept(t,k,seq);continue
   if len(seq)==12+nd:
    for tail in roots(seq[-1]+b):
     try:
      v=t.copy()
      if v.feed(tail):accept(v,k,seq+tail)
     except (ValueError,zlib.error):pass
  except (ValueError,zlib.error):pass
 # An FFS cylinder group may use a small run before the first superblock.
 # If a monotone extrapolation reaches a group boundary inside the erased
 # range, try a whole such run from a different group before the suffix.
 tried_bridge=0
 if not answers and right and l!=r:
  sb=a+8192
  lead=struct.unpack_from('<I',d,sb+8)[0]*f
  span=struct.unpack_from('<I',d,sb+47*4)[0]*f
  cg=struct.unpack_from('<I',d,sb+44)[0]
  if span>=b*128 and 0<lead<=b*8 and not lead%b and 1<cg<=256:
   cuts=[u for u in range(1,128-lead//b) if (left+u*b-a)%span==0]
   for u in cuts:
    for g in range(1,cg):
     base=a+g*span
     if base==left+u*b:continue
     middle=list(range(base,base+lead,b));v=u+len(middle)
     seq=prefix+l[:u]+middle+r[v:]+after;tried_bridge+=1
     try:
      t=State()
      marker=('pre_superblock',u,g,len(middle))
      if t.feed(seq):accept(t,marker,seq);continue
      if len(seq)==12+nd:
       for trail in roots(seq[-1]+b):
        try:
         y=t.copy()
         if y.feed(trail):accept(y,marker,seq+trail)
        except (ValueError,zlib.error):pass
     except (ValueError,zlib.error):pass
 rec=dict(bridge_trials=tried_bridge,status='no_match' if not answers else 'ambiguous',tested=tested,edge_candidate=edge,divergent=(l!=r))
 if len(answers)==1:
  h,(n,out,cut)=next(iter(answers.items()))
  rec.update(status='ok',sha256=h,compressed=n,decoded=out,split=cut)
 return rec
def experiments(d):
 a,b,f=layout(d)
 heads=[m.start() for m in re.finditer(b'\x1f\x8b\x08',d) if m.start()>=a and (m.start()-a)%b==0]
 runs=[]
 for p in heads:
  for sector in range(b//512):
   at=p+12*b+sector*512
   if at+512>len(d):continue
   saved=d[at:at+512];d[at:at+512]=b'\xff'*512
   start=time.perf_counter()
   try:rec=solve(d,p)
   except (ValueError,zlib.error,struct.error) as ex:rec=dict(status='scope',error=str(ex))
   finally:d[at:at+512]=saved
   # The count below is evaluation-only. It is read after solve and is not a solver input.
   active=sum(v!=0 for v in struct.unpack('<128I',saved))
   runs.append(dict(start=p,sector=sector,offset=at,active=active,sec=time.perf_counter()-start,**rec))
  print(p, [(r['sector'],r['status'],r.get('split')) for r in runs[-b//512:] if r['active'] and (r['status']!='ok' or r.get('divergent'))],file=sys.stderr,flush=True)
 return dict(scheme='one sector of 512 bytes replaced by FF in memory at a time',heads=heads,runs=runs)
if __name__=='__main__':
 d=bytearray(Path(sys.argv[1]).read_bytes());h=hashlib.sha256(d).hexdigest()
 r=experiments(d)
 assert hashlib.sha256(d).hexdigest()==h
 r['image_sha256']=h
 print(json.dumps(r,indent=1))


