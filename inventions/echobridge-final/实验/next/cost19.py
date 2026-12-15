"""Exact duplicate-window control. No hash-only merging. Fixed, already known true-tail subgroups.
The initial uncompressed lengths play no role in deciding the length-free CRC."""
from trace17 import *
import statistics
def lookup(src):
 q=json.loads(src.read_text())
 pairs=[]
 for e in q['experiments'][0]['cases']:
  for h in e['hits']:
   end=e['pos']+h['jump']+h['size']
   for a in q['tails']:
    if a['end']==end:pairs.append(a)
 assert len(pairs)==1
 return pairs[0],q['digest']
def dedup(ev,raw,phase,n,expected):
 k=len(ev)//R
 t=time.monotonic();seen={};order=[];groups=[];prefix=[]
 for i in range(0,len(ev),R):
  w=ev[i+16:i+R];h=hashlib.sha256(w).digest()
  match=seen.setdefault(h,[])
  for j,r in match:
   if w==ev[j+16:j+R]:break
  else:r=len(groups);groups.append(i);match.append((i,r))
  order.append(r);prefix.append(struct.unpack_from('<I',ev,i+12)[0])
 elapsed=time.monotonic()-t
 print('class collapse',k,len(groups),flush=True)
 checks=[];start=time.monotonic()
 for x in range(0,len(groups),32):
  subset=groups[x:x+32]
  dat=b''.join(bytes(16)+ev[i+16:i+R]for i in subset)
  v=(U*len(subset))()
  assert DLL.stock17(raw,len(raw),phase,dat,len(subset),n,v)==0
  checks.extend(v)
  if x%2048==0:print(x,len(groups),flush=True)
 # Shift an input CRC through n appended octets using the native bit recurrence.
 def right(x):return (x>>1)^(0xedb88320 if x&1 else 0)
 def act(m,x):
  y=0
  while x:
   y^=m[(x&-x).bit_length()-1];x&=x-1
  return y
 m=[right(1<<i)for i in range(32)]
 inp=[1<<i for i in range(32)];p=8*n
 while p:
  if p&1:inp=[act(m,x)for x in inp]
  m=[act(m,x)for x in m];p//=2
 result=bytearray()
 for c,j in zip(prefix,order):result+=struct.pack('<I',act(inp,c)^checks[j])
 seconds=time.monotonic()-start
 assert result==expected
 return dict(k=k,classes=len(groups),group_s=elapsed,compute_s=seconds,expanded=len(groups)*n,vector=H(result))
def profile(ev,raw,phase,n,expected):
 so=ct.CDLL(str(P/'cost19.dll'));so.transfer.argtypes=[B,A,A,A,ct.c_void_p,A,A,ct.POINTER(U),ct.POINTER(I),B,B]
 k=len(ev)//R;table=[];lo=ct.create_string_buffer(n+1);hi=ct.create_string_buffer(n+1)
 for rnd in range(4):
  modes=[0,1,3,4]
  for m in modes[rnd:]+modes[:rnd]:
   output=(U*k)();stats=(I*9)()
   code=so.transfer(raw,len(raw),phase,n,ct.addressof(ct.c_ubyte.from_buffer(ev)),k,m,output,stats,lo,hi)
   assert code==0 and bytes(output)==expected
   if not table:sha=H(lo.raw[:n]+hi.raw[:n])
   assert sha==H(lo.raw[:n]+hi.raw[:n])
   table.append(dict(round=rnd,mode=m,stats=list(stats),crc=H(bytes(output)),bound_sha=sha))
 return table
def run(img,orig,tr,dst,task):
 a,digest=lookup(orig)
 p=a['a'];n=a['out']
 with img.open('rb')as f:
  assert hashlib.file_digest(f,'sha256').hexdigest()==digest
  f.seek(p//8);raw=f.read(a['end']-8-p//8)
 reference=tr.with_suffix('.crc').read_bytes()
 assert not dst.exists() and tr.stat().st_size==R*(len(reference)//4)
 with tr.open('rb')as g,mmap.mmap(g.fileno(),0,access=mmap.ACCESS_COPY)as ev:
  result=dict(src=digest,index=int(tr.stem),n=n,phase=p%8,trace=H(ev))
  if task=='dedup':result['control']=dedup(ev,raw,p%8,n,reference)
  elif task=='profile':result['methods']=profile(ev,raw,p%8,n,reference)
  else:raise ValueError('task')
  save(dst,result);print('verified',dst)
if __name__=='__main__':
 if not __debug__:raise SystemExit('Run without -O')
 run(*map(Path,sys.argv[1:5]),sys.argv[5])