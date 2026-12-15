"""EB16. Measure which output bits are invariant across every supplied history.
Quantifies consensus at local coordinates relative to a known DEFLATE block only."""
from pathlib import Path
import ctypes as ct,json,hashlib,time,statistics,sys,tempfile,zlib,random
P=Path(__file__).resolve().parent
H=lambda b:hashlib.sha256(b).hexdigest()
B,A,I=ct.c_char_p,ct.c_int,ct.c_int64
D=ct.CDLL(str(P/'envelope16.dll'))
D.bounds16.argtypes=[B,A,A,A,A,B,A,A,A,B,B]
D.pair16.argtypes=[B,A,A,A,A,B,A,A,ct.POINTER(I)]
names='copied varying varying_bits partial sources pair0_bytes pair0_bits best_bytes best_bits sufficient_bytes sufficient_bits possible fixed'.split()
def measure(d,w,m,repeat=5):
 n=m['n'];k=len(w)//32768
 assert k>=2 and len(w)==32768*k
 args=(d,len(d),m['phase'],m['stop'],m['final'],w,k,n)
 lo,hi=[ct.create_string_buffer(n+1) for _ in range(2)]
 def get(mode):
  now=time.perf_counter_ns()
  code=D.bounds16(*args,mode,lo,hi);elapsed=time.perf_counter_ns()-now
  if code:raise ValueError((mode,code))
  return lo.raw[:n],hi.raw[:n],elapsed
 l,h,_=get(0)
 for i in range(1,5):assert get(i)[:2]==(l,h)
 metrics=(I*len(names))()
 assert D.pair16(*args,metrics)==0
 q=dict(zip(names,metrics))
 mask=(int.from_bytes(l,'little')^int.from_bytes(h,'little')).to_bytes(n,'little')
 assert q['varying_bits']==int.from_bytes(mask,'little').bit_count()
 assert q['fixed']==mask.count(0)and q['partial']==n-q['fixed']-mask.count(255)
 assert (int.from_bytes(l,'little')&int.from_bytes(h,'little'))==int.from_bytes(l,'little')
 assert q['best_bits']<=q['varying_bits']and q['best_bytes']<=q['varying']
 assert q['possible']==k*(k-1)//2
 times=[[] for _ in range(5)];seq=list(range(5));random.Random(H(w)).shuffle(seq)
 for turn in range(repeat):
  for i in seq[turn:]+seq[:turn]:
   x,y,t=get(i);assert (x,y)==(l,h);times[i].append(t)
 return dict(q,k=k,n=n,sha256=H(l+h),times=times,median=[statistics.median(v)for v in times]if repeat else [])
def fixtures():
 results=[];rng=random.Random(76101)
 for k in (3,4,16):
  # Same bytes except the last 1000. Three values may agree pairwise on
  # individual bits even though all three bits can vary across the family.
  base=bytes(range(256))*128
  w=b''.join(base[:-1000]+bytes([i%3])*1000 for i in range(k))
  for msg in (b'',b'\x00'*5000,bytes(range(256))*259,rng.randbytes(16000)):
   for level in [0,1,9]:
    z=zlib.compressobj(level,zlib.DEFLATED,-15,zdict=w[:32768]);d=z.compress(msg)+z.flush()
    obs=measure(d,w,dict(n=len(msg),phase=0,stop=len(d)*8,final=True),0)
    outs=[]
    for j in range(k):
     s=zlib.decompressobj(-15,zdict=w[j*32768:(j+1)*32768]);outs.append(s.decompress(d));assert s.eof
    a=bytearray(outs[0]);b=a.copy()
    for v in outs[1:]:
     for j,t in enumerate(v):a[j]&=t;b[j]|=t
    assert H(a+b)==obs['sha256'];results.append(obs)
 return results
def examine(e,cache):
 meta=e['window'];ix=meta['native_ix']
 if len(ix)<3:return
 d=(cache/(e['key']+'.raw')).read_bytes();wa=(cache/(e['key']+'.w')).read_bytes()
 assert H(d+wa)[:24]==e['key']
 w=b''.join(wa[i*32768:(i+1)*32768]for i in ix)
 v={k:e[k]for k in ('image','inode','gap','key')}
 return dict(v,**measure(d,w,meta))
def run(cache,dst):
 from assay import collect
 if dst.exists():raise ValueError('choose new destination')
 rows=[];result=dict(engine=H((P/'envelope16.dll').read_bytes()),tests=fixtures(),rows=rows)
 def include(es,folder):
  for e in es:
   row=examine(e,folder)
   if row:
    rows.append(row)
    if len(rows)%10==0:print(len(rows),flush=True)
    dst.with_suffix('.tmp').write_text(json.dumps(result,separators=(',',':')));dst.with_suffix('.tmp').replace(dst)
 with tempfile.TemporaryDirectory()as root:include(collect(Path(root)),Path(root))
 assert len(rows)==75
 for folder in ('seams','加测'):
  for path in sorted((P/folder).glob('*.json')):
   include((x for x in json.loads(path.read_text()) if x.get('key')),cache)
 assert len(rows)==417
 print('finished',len(rows))
if __name__=='__main__':
 if not __debug__:raise SystemExit('Run Python without -O')
 run(Path(sys.argv[1]),Path(sys.argv[2]))