"""Look for one long displaced tail, including backward jumps anywhere in the original disk.
Use the original raw image and a single-gap scan for its unresolved headers; no allocation data.
Proofs filter hypotheses only. Never extract candidate files. Read-only."""
from seek import *
import subprocess,struct
kernel=ct.CDLL(str(P/'bridge.dll'))
kernel.track.argtypes=[ct.c_char_p,A,A,ct.POINTER(I),ct.POINTER(A),A]
kernel.bridge.argtypes=[ct.c_char_p,A,ct.c_char_p,A,A,I,I,I,I,A,ct.POINTER(I),ct.POINTER(A),A]
def index(d,idx):
 t=time.perf_counter_ns()
 # Keep the first non-final dynamic header of each contiguous chain. The
 # last block and any intervening stored/fixed blocks are decoded with zlib.
 dyn=sorted({int(v[0])for row in open(idx,'rb')if (v:=row.split())[-1]==b'2'})
 followers=set();stat=(I*3)();at=(A*32768)();tried=offered=finished=0;out=[]
 for a in dyn:
  if a in followers:continue
  start=a//8
  # Grow the read slice only if all supplied bytes were consumed at the first pass.
  for size in (1<<20,1<<26):
   raw=d[start:start+size];k=kernel.track(raw,len(raw),a%8,stat,at,len(at))
   assert k>=0
   offered+=len(raw)
   if stat[0]or stat[2]<len(raw)or len(raw)<size:break
  tried+=1
  followers.update(start*8+v for v in at[:k])
  if not stat[0]:continue
  finished+=1;end=start+stat[0]+8
  if end>len(d)or end-start<65536 or k<2:continue
  crc,n=struct.unpack_from('<II',d,end-8)
  rem=n-stat[1]
  if not(0<rem<=1<<28):continue
  out.append(dict(a=a,end=end,required=rem,out=stat[1],isize=n,crc=crc,blocks=k+1))
 return out,dict(dynamic=len(dyn),tried=tried,finished=finished,offered=offered,elapsed=time.perf_counter_ns()-t)
def run(d,seq,tails,gate):
 rows=[];s=time.perf_counter_ns()
 for p in seq:
  data=d[p:p+67108864]
  counts=[0]*9;hits=[]
  for a in tails:
   pos=a['a'];end=a['end'];b=(pos+7)//8
   origin=max(0,((b+4095)//4096)*4096-65536)
   if b<=origin:continue
   raw=d[origin:b]
   cap=16384;v=(I*9)()
   while True:
    opts=(A*(cap*2))()
    k=kernel.bridge(data,len(data),raw,len(raw),pos-origin*8,p,origin,end,a['required'],gate,v,opts,cap)
    if k!=-2:break
    cap*=2
    if cap>262144:raise ValueError('evidence cap')
   assert k>=0
   counts=[x+y for x,y in zip(counts,v)]
   for i in range(k):
    c,off=opts[2*i:2*i+2];to=origin+off
    raw2=d[p:p+c]+d[to:end]
    try:
     z=zlib.decompressobj(31);o=z.decompress(raw2,268435457)
     if z.eof and not z.unused_data and not z.unconsumed_tail and len(o)<=268435456:
      hits.append(dict(cut=c,jump=to-p-c,size=len(raw2),sha256=H(raw2),output_size=len(o),output_sha256=H(o)))
    except zlib.error:pass
  rows.append(dict(pos=p,counters=counts,hits=hits))
 return dict(gate=gate,cases=rows,ns=time.perf_counter_ns()-s)
def main(img,src,idx,dst):
 q=json.loads(src.read_text())
 assert q['failed']==len(q['cases'])and all(e['same']for e in q['cases'])
 seq=[r['pos']for r in q['cases']if not r['runs'][0]['hits']]
 # Always regenerate the scanner input when no cache is explicitly supplied.
 if not idx.exists():
  with idx.with_suffix('.creating').open('xb')as f:subprocess.run([str(P.parent/'chain.exe'),img.name],cwd=img.parent,stdout=f,check=True)
  idx.with_suffix('.creating').replace(idx)
 with img.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as d:
  assert H(d)==q['sha256'];tails,info=index(d,idx)
  print(img.name,info,len(tails),len(seq),flush=True)
  j=dict(image=img.name,digest=q['sha256'],index_sha=H(idx.read_bytes()),index=info,tails=tails,experiments=[])
  save(dst,j)
  for gate in (1,0):
   v=run(d,seq,tails,gate);j['experiments'].append(v)
   print(gate,round(v['ns']/1e9,3),sum(len(r['hits']) for r in v['cases']),[sum(r['counters'][ix]for r in v['cases'])for ix in range(8)],flush=True)
   save(dst,j)
  x,y=j['experiments'];assert [(r['pos'],r['hits'])for r in x['cases']]==[(r['pos'],r['hits'])for r in y['cases']]
if __name__=='__main__':
 if not __debug__:raise SystemExit('Use Python without -O.')
 main(*map(Path,sys.argv[1:]))
