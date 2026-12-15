"""External component test only. Ground-truth extents are used to obtain intact control streams.
These cross-history permutations are not new damaged-disk cases."""
import statistics,json,time,sys,ctypes as ct,hashlib,zlib,tempfile,subprocess
from pathlib import Path
from graph import lib,piece,PAIRED
P=Path(__file__).resolve().parent
def head(d):
 assert d[:3]==b'\x1f\x8b\x08'
 f=d[3];k=10
 if f&4:k+=2+int.from_bytes(d[k:k+2],'little')
 for bit in (8,16):
  if f&bit:k=d.index(0,k)+1
 return k+2*(f&2!=0)
def pick(src,q,c):
 d=bytearray()
 for p,n in q['runs']:
  src.seek(p);d+=src.read(min(n,2097152-len(d)))
  if len(d)==2097152:break
 d=bytes(d[head(d):]);A=[]
 with tempfile.TemporaryDirectory() as wd:
  (Path(wd)/'prefix.bin').write_bytes(d)
  log=subprocess.run([str(P/'islands.exe'),'prefix.bin'],cwd=wd,capture_output=True,check=True).stdout
 for line in log.splitlines():
  a,b,n,t=map(int,line.split())
  if t!=2 or a<65536*8 or b>=len(d)*8 or n>2000000:continue
  ctx=piece(c,d[:(a+7)//8],0,a,0,b'',12000000)
  if ctx is None or len(ctx)<32768:continue
  raw=d[a//8:(b+7)//8];history=ctx[-32768:];stop=b-8*(a//8)
  actual=piece(c,raw,a%8,stop,0,history,n)
  assert actual is not None and len(actual)==n
  full=piece(c,d[:(b+7)//8],0,b,0,b'',14000000)
  assert full==ctx+actual
  A.append((a,b,n,history,raw,stop))
  if len(A)>=8:break
 return A
def run(img,ver):
 ref=json.loads((P/'FFS'/('reference'+ver+'.json')).read_text('utf8'))
 c=lib();rows=[]
 custom=ct.CDLL(str(P/'control'/'tagged.dll'))
 custom.tagged.argtypes=[ct.c_char_p,ct.c_int,ct.c_int,ct.c_int,ct.c_int,ct.c_char_p,ct.POINTER(ct.c_int)]
 with img.open('rb') as fp:
  assert hashlib.file_digest(fp,'sha256').hexdigest()==ref['sha256']
  for q in ref['entries']:
   A=pick(fp,q,c)
   for a,b,n,h,d,stop in A:
    histories=list(dict.fromkeys(t[3]for t in A))
    def block(hist):return piece(c,d,a%8,stop,0,hist,n)
    t=time.perf_counter_ns();regular=[block(u)for u in histories];ns1=time.perf_counter_ns()-t
    t=time.perf_counter_ns();x,y=[block(u)for u in PAIRED];assert x is not None and y is not None
    pairs=(ct.c_int*(2*n))();num=c.build_index(x,y,None,n,pairs,n)
    assert 0<=num<=n
    m=ct.create_string_buffer(x,n);via=[]
    for hist in histories:
     crc=c.fill_crc(m,n,hist,pairs,num);via.append((m.raw,crc))
    ns2=time.perf_counter_ns()-t
    assert via==[(r,zlib.crc32(r))for r in regular]
    # Compare the map builders only. Same allocated destination arrays.
    # The pinned direct reader emits a 16-bit symbol array; paired mode
    # uses the unmodified raw inflater and sparse native mapping.
    def bench(which):
     start=time.perf_counter_ns()
     for _ in range(4):
      if which==0:
       l0=block(PAIRED[0]);l1=block(PAIRED[1])
       cnt=c.build_index(l0,l1,None,n,pairs,n)
      else:
       cnt=custom.tagged(d,len(d),a%8,stop,n,tmp,pp)
      assert cnt==num
     return (time.perf_counter_ns()-start)/4
    tmp=ct.create_string_buffer(n);pp=(ct.c_int*(n*2))()
    times=[[],[]]
    for mode in (0,1,1,0,1,0,0,1):times[mode].append(bench(mode))
    assert pairs[:2*num]==pp[:2*num]
    for hist,o in zip(histories,regular):
     newcrc=c.fill_crc(tmp,n,hist,pp,num)
     assert tmp.raw==o and newcrc==zlib.crc32(o)
    rows.append(dict(paired_map_ns=statistics.median(times[0]),direct_map_ns=statistics.median(times[1]),name=q['name'],pos=a,stop=b,n=n,history_bytes=num,compared=len(regular),variants=len(set(regular)),ordinary_ns=ns1,template_ns=ns2))
   print(ver,q['name'],len(A),flush=True)
 return rows
if __name__=='__main__':
 allrows=[(v,row) for v,path in zip(('77','78'),sys.argv[1:3])for row in run(Path(path),v)]
 assert allrows
 with open(sys.argv[3],'x',encoding='utf8')as f:json.dump(allrows,f,indent=1)
 print(len(allrows),sum(r['compared']for _,r in allrows),sum(r['variants']>1 for _,r in allrows))