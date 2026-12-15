"""Independent two-gap verification; run with an explicit EB7 directory and a fresh report path.
Python's ordinary gzip decoder receives fully concatenated bytes for each geometrically possible
path. No EB7 pruning, memoization, state copying or candidate-selection logic is used as truth.
Optional --fedora IMAGE --reference JSON checks real three-run application files on known layouts.
"""
import argparse, hashlib, json, sys, zlib, struct, itertools, random
from pathlib import Path
G=4096
def sha(x):return hashlib.sha256(x).hexdigest()
def pack(x):return struct.pack('<I',x)
def check(b,why='check'): 
 if not b:raise RuntimeError(str(why))
def digest(x):return sha(json.dumps(x,separators=(',',':'),ensure_ascii=True).encode('ascii'))
def frame(payload,raw,head):
 b=head+payload+pack(zlib.crc32(raw))+pack(len(raw))
 check(zlib.decompress(b,31)==raw)
 return b
def extra(n):
 return b'\x1f\x8b\x08\x04'+bytes(6)+struct.pack('<H',n-12)+b'\x71'*(n-12)
def meta(n):
 h=b'\x1f\x8b\x08\x1e'+bytes(6)+struct.pack('<H',n-12)+b'\x71'*(n-12)+b'name.bin\x00unit test\x00'
 return h+struct.pack('<H',zlib.crc32(h)&65535)
def compress(raw,level,strategy,head):
 c=zlib.compressobj(level,zlib.DEFLATED,-15,8,strategy)
 return frame(c.compress(raw)+c.flush(),raw,head)
def bits():
 out=bytearray()
 def emit(x,n):
  out.extend((x>>k)&1 for k in reversed(range(n)))
 def val(x,n):
  out.extend((x>>k)&1 for k in range(n))
 def done():
  val(0,(-len(out))%8)
  return bytes(sum(b<<j for j,b in enumerate(out[i:i+8]))for i in range(0,len(out),8))
 return emit,val,done
def dyn(abc=b'ABC',final=True,count=39184):
 # A single dynamic table uses three two-bit literals and an EOB, with length histogram
 # identical for different alphabets. The chronology places the wrong table first.
 emit,val,done=bits()
 val(4+int(final),3);val(0,5);val(0,5);val(14,4)
 for i in (16,17,18,0,8,7,9,6,10,5,11,4,12,3,13,2,14,1):val({0:1,1:2,2:2}.get(i,0),3)
 for i in range(257):
  if i==256 or i in abc:emit(3,2)
  else:emit(0,1)
 emit(2,2)
 for j in range(count):emit(j%3,2)
 emit(3,2)
 if not final:val(3,3);val(0,7)
 return frame(done(),bytes(abc[i%3]for i in range(count)),extra(G))
def fixed(raw):
 emit,val,done=bits();val(3,3)
 for x in raw:
  if x<144:emit(48+x,8)
  else:emit(256+x,9)
 emit(0,7)
 return frame(done(),raw,extra(G))
def oracle(d,left,g1,mid,g2,span):
 paths=[];proposals=0
 factors=[range(G,k+1,G)for k in (left,g1,mid,g2)]
 for c,a,u,b in itertools.product(*factors):
  s=c+a;y=s+u+b
  if y>=len(d):continue
  proposals+=1
  src=d[:c]+d[s:s+u]+d[y:y+span]
  dec=zlib.decompressobj(31)
  try:o=dec.decompress(src)
  except zlib.error:continue
  # A genuine second discontinuity must consume at least one byte of the final run.
  used=len(src)-len(dec.unused_data)
  if not dec.eof or used<=c+u or dec.unconsumed_tail or len(o)>268435456:continue
  paths.append((c,a,u,b,used-c-u,used,len(o),sha(src[:used]),sha(o)))
 return sorted(paths),proposals
def compact(v):
 return tuple(v[k]for k in ('cut','gap1','mid','gap2','suffix','size','output_size','sha256','output_sha256'))
def audit(eb,case):
 name,d,args,step,truth=case
 expect,proposals=oracle(d,*args)
 result=dict(name=name,input_sha256=sha(d),limits=args,step=step,geometric=proposals,oracle_hits=len(expect),oracle_sha256=digest(expect),modes=[])
 if len(expect)<=4:result['paths']=expect
 if truth:
  result['physical_match']=truth in expect
  check(truth in expect,(name,'known run outside oracle'))
 if name.startswith('negative-'):check(not expect,name)
 if name.startswith('positive-'):check(expect,name)
 comparable=[]
 for m in range(5):
  try:
   out=eb.test(d,*args,m,step)
   got=sorted(map(compact,out['hits']));counts=out['metrics']
   r=dict(mode=m,passed=got==expect,valid=len(got),tried=counts['tried'],tokens=counts['tokens'],replays=counts['replays'],hits=counts['hits'],size_hits=counts['size_hit'],invalid_hits=counts['invalid_hit'],allocations=counts['allocated'],clears=counts['clears'])
   if got!=expect:
    r['mismatch']=dict(extra=sorted(set(got)-set(expect))[:2],lost=sorted(set(expect)-set(got))[:2])
   comparable.append(counts)
  except Exception as e:
   r=dict(mode=m,passed=False,error=repr(e));comparable.append(None)
  result['modes'].append(r)
 result['passed']=all(v['passed']for v in result['modes'])
 result['one_vs_four_counts']=bool(comparable[1]is not None and comparable[1]==comparable[4])
 return result
def manufactured():
 filler=b'\xff'*G
 yield 'negative-short-header',b'\x1f\x8b\x08'+bytes(8),(G,G,G,G,G),512,None
 for k in [20,2*G,4*G-1,4*G,4*G+1]:
  yield 'negative-tail-'+str(k),extra(G)+bytes(k-G) if k>=G else extra(G)[:k],(G,G,G,G,G),512,None
 # Same compressed suffix under two different canonical alphabets.
 A=dyn();B=dyn(b'IJK');C=dyn(final=False)
 for label,W in [('permuted',B),('same',A),('BFINAL',C)]:
  d=A[:G]+filler+A[G:2*G]+W[G:2*G]+filler+A[2*G:]
  for step in (32,511,512,1031,8192):
   yield 'positive-'+label+'-'+str(step),d,(G,2*G,G,2*G,len(A)-2*G),step,None
 # A shared suffix has different permitted read limits under different middle run lengths.
 f=fixed(b'A'*(4*G+90));d=f[:G]+filler+f[G:3*G]+f[2*G:3*G]+f[3*G:]
 for k in [-1,0,1]:
  yield ('negative-' if k<0 else 'positive-')+'censored-'+str(k),d,(G,G,2*G,G,len(f)-3*G+k),128,None
 # A valid suffix leaves the same size on two candidate paths, but byte content and CRC differ.
 w=fixed(b'A'*200+b'B'+b'A'*(4*G+90-201))
 d=f[:G]+filler+f[G:2*G]+w[G:2*G]+filler+f[2*G:]
 yield 'positive-different-prefix-CRC',d,(G,2*G,G,2*G,len(f)-2*G),512,None
 seq=random.Random(94366261)
 for j in range(42):
  t=(0,1,6,9,3,5)[j%6];s=(0,0,zlib.Z_FIXED,zlib.Z_HUFFMAN_ONLY,zlib.Z_RLE,zlib.Z_FILTERED)[j%6]
  n=2*G+(j%4)*G+1100+j
  payload=bytes(seq.randrange(48 if j%7 else 256) for _ in range(n*2))
  h=(meta(G-5),extra(G),meta(2*G-9),extra(230),meta(G+1),extra(2*G))[j%6]
  raw=compress(payload,t,s,h)
  c=G*(1+j%2);u=G*(1+(j//3)%2)
  check(len(raw)>c+u,('fixture too small',j))
  g=G*(1+(j//5)%3);v=G*(1+(j//7)%3)
  d=raw[:c]+seq.randbytes(g)+raw[c:c+u]+seq.randbytes(v)+raw[c+u:]
  size=len(raw)-c-u;step=(32,67,256,511,512,8192)[j%6]
  lim=(2*G,3*G,2*G,3*G,size)
  yield 'positive-varied-'+str(j),d,lim,step,None
  e=bytearray(d);q=(-8,-4,-2)[j%3];e[q]^=64
  yield 'negative-corrupt-trailer-'+str(j),bytes(e),lim,step,None
  yield 'negative-shorter-'+str(j),d[:-1],lim,step,None
 # Many physical paths can produce a valid member; preserve all, including duplicates.
 head=b'\x1f\x8b\x08\x08'+bytes(6)
 end=b'\x00'+zlib.compress(b'Hi!',wbits=31)[10:]
 d=head+b'X'*(36*G-len(head))+end.ljust(G,b'\x00')*128
 yield 'positive-capacity',d,(2*G,32*G,2*G,128*G,G),512,None

def real(path,reference):
 inventory=json.loads(reference.read_text('utf-8-sig'))
 if isinstance(inventory,list):inventory,=[o for o in inventory if o['image']==path.name]
 expected='40edf7d886cb2c3c2b6b9a70a3e39ffc99478b29b4af6c33a2431f313a8d0e8a'
 with path.open('rb')as f:
  check(hashlib.file_digest(f,'sha256').hexdigest()==expected==inventory['image_sha256'])
  subset=sorted((e for e in inventory['entries']if len(e['runs'])==3),key=lambda e:e['runs'][0][0])
  check(len(subset)==3)
  for e in subset:
   (pos,c),(s,u),(y,suffix)=e['runs']
   a=s-pos-c;b=y-s-u
   # Conditional boundaries: take the next power of two for each observed extent or gap;
   # both implementations receive all bytes in this box but no candidate offsets.
   args=tuple(1<<(q-1).bit_length()for q in (c,a,u,b,suffix))
   f.seek(pos);d=f.read(sum(args))
   truth=(c,a,u,b,suffix,e['size'],e['output_size'],e['sha256'],e['output_sha256'])
   yield 'fedora11-known-'+str(pos),d,args,512,truth
def summary(rows):
 return dict(cases=len(rows),passed=sum(v['passed']for v in rows),
  geometric=sum(v['geometric']for v in rows),valid=sum(v['oracle_hits']for v in rows),
  positive=sum(v['oracle_hits']>0 for v in rows),
  mode1_equals_mode4=sum(v['one_vs_four_counts']for v in rows),
  physical_match=sum(v.get('physical_match',False) for v in rows),
  mode2_fewer_tokens_than_mode1=sum(v['modes'][2].get('tokens',0)<v['modes'][1].get('tokens',0)for v in rows),
  mode_tokens=[sum(v['modes'][j].get('tokens',0) for v in rows)for j in range(5)],
  mode_replays=[sum(v['modes'][j].get('replays',0) for v in rows)for j in range(5)])
if __name__=='__main__':
 if not __debug__:raise SystemExit('Use standard Python without -O')
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('engine',type=Path);parser.add_argument('report',type=Path)
 parser.add_argument('--fedora',type=Path);parser.add_argument('--reference',type=Path)
 parser.add_argument('--real-only',action='store_true')
 opt=parser.parse_args();base=opt.engine.resolve()
 check(not opt.report.exists(),'choose a fresh report')
 check((opt.fedora is None)==(opt.reference is None))
 check(not opt.real_only or opt.fedora)
 def hashes():return {k:sha((base/k).read_bytes())for k in ('two.cpp','two.dll','two.py','seek.py','seek.dll','codebook.hpp')}
 stock=hashes()
 sys.path.insert(0,str(base));import two
 check(Path(two.__file__).resolve().parent==base and two.P==base)
 written=dict(engine=stock,script=sha(Path(__file__).read_bytes()),python=sys.version.split()[0],zlib=zlib.ZLIB_RUNTIME_VERSION)
 if not opt.real_only:
  a=[audit(two,c)for c in manufactured()]
  written.update(constructed=a,constructed_total=summary(a));print(written['constructed_total'],flush=True)
 if opt.fedora:
  r=[]
  for case in real(opt.fedora,opt.reference):
   result=audit(two,case);r.append(result)
   print(result['name'],result['passed'],result['geometric'],result['oracle_hits'],flush=True)
  written.update(known_fedora=r,known_fedora_total=summary(r),img_sha256='40edf7d886cb2c3c2b6b9a70a3e39ffc99478b29b4af6c33a2431f313a8d0e8a')
  print(written['known_fedora_total'],flush=True)
 check(hashes()==stock,'version changed: rerun')
 written['all_passed']=all(v['passed']for label in ('constructed','known_fedora')for v in written.get(label,[]))
 tmp=opt.report.with_suffix('.tmp')
 with tmp.open('x',encoding='utf8')as f:json.dump(written,f,ensure_ascii=False,separators=(',',':'))
 tmp.replace(opt.report)
 if not written['all_passed']:raise SystemExit(1)
