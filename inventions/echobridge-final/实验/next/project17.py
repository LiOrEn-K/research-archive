"""Check every path's projected CRC against a prior stock zlib vector; compare
two real byte probes with a conventional wide-symbol parser on the same input."""
from trace17 import *
import random
proj=ct.CDLL(str(P/'project17.dll'))
proj.transfer.argtypes=[B,A,A,A,ct.c_void_p,A,A,ct.POINTER(U),ct.POINTER(I),B,B]
def check(raw,phase,n,ev,k,full=True):
 k=int(k);assert len(ev)==k*R
 results=[];rows=[]
 for mode in range(3 if full else 2):
  out=(U*k)();lo=ct.create_string_buffer(n+1);hi=ct.create_string_buffer(n+1);stats=(I*9)()
  rc=proj.transfer(raw,len(raw),phase,n,ct.addressof(ct.c_ubyte.from_buffer(ev)),k,mode,out,stats,lo,hi)
  assert rc==0,(rc,k,n)
  l,h=lo.raw[:n],hi.raw[:n];v=bytes(out)
  if not mode:
   first=(v,l,h)
  else:assert (v,l,h)==first,'projection mismatch'
  rows.append(list(stats))
 assert all(x[:5]==rows[0][:5]for x in rows)
 mask=(int.from_bytes(l,'little')^int.from_bytes(h,'little')).to_bytes(n,'little')
 assert (int.from_bytes(l,'little')&int.from_bytes(h,'little'))==int.from_bytes(l,'little')
 return v,dict(archive_checks=H(v),bounds=H(l+h),fixed=mask.count(0),variable=n-mask.count(0),variable_bits=int.from_bytes(mask,'little').bit_count(),partial=n-mask.count(0)-mask.count(255),metrics=rows)
def fixtures():
 tests=[];r=random.Random(457082)
 for x in range(8):
  k=4;w=[r.randbytes(32768)for _ in range(k)]
  w[1]=w[0];heads=[r.getrandbits(32)for _ in range(k)]
  e=bytearray().join(struct.pack('<IIII',0,0,32768,c)+h for c,h in zip(heads,w))
  for level in (0,1,6,9):
   msg=w[0][-5000:]*(1+x)+r.randbytes(70*x)+b'X'*(7000-x)
   z=zlib.compressobj(level,zlib.DEFLATED,-15,zdict=w[0]);raw=z.compress(msg)+z.flush()
   tmp=[]
   for h in w:
    g=zlib.decompressobj(-15,zdict=h);tmp.append(g.decompress(raw));assert g.eof
   v=struct.pack('<4I',*(zlib.crc32(b,c)for b,c in zip(tmp,heads)))
   data,q=check(raw,0,len(msg),e,4)
   assert v==data
   assert q['bounds']==H(bytes(a&b&c&d for a,b,c,d in zip(*tmp))+bytes(a|b|c|d for a,b,c,d in zip(*tmp)))
   tests.append(q)
 return tests
def replay(img,src,folder,dst):
 q=json.loads(src.read_text());rows=[]
 if dst.exists():raise RuntimeError('choose new destination')
 with img.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as d:
  assert H(d)==q['sha']
  for i,r in enumerate(q['rows']):
   if not r or not r['k']or 'stock'not in r:continue
   k=r['k'];a=q['tails'][r['idx']];pos=a['a'];end=a['end'];n=a['out']
   tr=folder/(str(i)+'.trace');reference=tr.with_suffix('.crc').read_bytes()
   assert H(reference)==r['stock']
   raw=d[pos//8:end-8];phase=pos%8
   with tr.open('rb')as g,mmap.mmap(g.fileno(),0,access=mmap.ACCESS_COPY)as ev:
    assert H(ev)==r['sha']
    v,row=check(raw,phase,n,ev,k,k*n<=2**31)
    assert v==reference
    # Evaluate direct suffix rewrite only on a bounded common sample if the full
    # cost would exceed two GiB. Never report this as a whole-population test.
    small=min(k,64)
    _,sample=check(raw,phase,n,bytearray(ev[:small*R]),small)
    row.update(sample=sample,sample_n=small,row=i,pos=r['pos'],k=k,n=n,phase=phase,all_outputs=k*n)
    rows.append(row);print(i,k,n,row['fixed'],row['variable'],row['metrics'],flush=True)
 report=dict(engine=H((P/'project17.dll').read_bytes()),sha=q['sha'],population=len(q['heads'])*len(q['tails']),computed=len([r for r in q['rows']if r]),rows=rows)
 save(dst,report)
if __name__=='__main__':
 if not __debug__:raise SystemExit('Run without -O')
 if len(sys.argv)==2:save(Path(sys.argv[1]),fixtures())
 else:replay(*map(Path,sys.argv[1:]))