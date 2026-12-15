"""Compare four-piece search, separate zlib baseline, and direct Python enumeration."""
from control import *
def stored(n):
 x=random.Random(9714+n).randbytes(n)
 # A single block allows precise suffix lengths, even a cut in the trailer.
 if n<=65535:
  import struct
  return b'\x1f\x8b\x08'+bytes(7)+b'\x01'+struct.pack('<HH',n,n^65535)+x+struct.pack('<II',zlib.crc32(x),n)
 return gzip.compress(x,compresslevel=0,mtime=0)
def coded(seed,n,mode):
 r=random.Random(seed);x=bytes(r.randrange(32)for j in range(n))
 z=zlib.compressobj(6,zlib.DEFLATED,31,8,mode)
 return z.compress(x)+z.flush()
def split(g,a,b,c,p=1,q=1,r=1,pad=True):
 e=(a+b+c)*G
 check(len(g)>e,'positive suffix needed')
 head=g[:a*G];second=g[a*G:(a+b)*G];third=g[(a+b)*G:e]
 return head+b'\xc7'*(G*p)+second+b'\xf1'*(G*q)+third+b'\xe5'*(G*r)+g[e:]+(bytes(G)if pad else b'')
def groups():
 for tail in (1,2,7,8,9,97,2836,4096,4097):
  g=stored(G*3+tail-23)
  check(len(g)==G*3+tail,'stored template')
  tr=split(g,1,1,1,pad=False)
  yield 'small-tail-'+str(tail),tr,3,2,max(8,tail),1
  if tail>8:yield 'short-limit-'+str(tail),tr,3,2,tail-1,0
  e=tr[:-1]+bytes([tr[-1]^1])
  yield 'wrong-size-'+str(tail),e,3,2,max(8,tail),0
  bad=g[:-8]+bytes([g[-8]^1])+g[-7:]
  yield 'wrong-crc-'+str(tail),split(bad,1,1,1),3,2,max(8,tail),0
 g=stored(3*G+900)
 repeated=g[:G]+bytes(G)+g[G:2*G]+bytes(G)+g[G:2*G]+bytes(G)+g[2*G:3*G]+bytes(G)+g[3*G:]
 yield 'two-valid-paths',repeated,3,3,4096,2
 yield 'jump-boundary',split(g,1,1,1,2,2,2),3,2,4096,1
 yield 'past-jump-limit',split(g,1,1,1,3,2,2),3,2,4096,0
 yield 'cut-exactly-sixteen',split(stored(16*G+750),5,7,4),16,1,4096,1
 yield 'past-cut-limit',split(stored(16*G+750),5,7,4),15,1,4096,0
 for j in range(6):
  for kind,strategy in [('fixed',zlib.Z_FIXED),('dynamic',zlib.Z_DEFAULT_STRATEGY)]:
   g=coded(1917+j,32000,strategy)
   check((g[10]>>1)&3==(1 if kind=='fixed'else 2),'block type')
   a=1+(j%2);b=1+(j//2%2);c=1
   check((a+b+c)*G<len(g),'compressed too short')
   data=split(g,a,b,c,1+j%2,1,2)
   yield kind+str(j),data,5,2,65536,1
   bad=g[:-8]+bytes([g[-8]^65])+g[-7:]
   yield 'bad-'+kind+str(j),split(bad,a,b,c,1+j%2,1,2),5,2,65536,0
def run(home,dst):
 check(not dst.exists(),'fresh destination')
 api,version=engine(home)
 rows=[]
 for name,d,p,k,s,m in groups():
  a=search(api,0,d,p,k,s)
  b=ordinary(0,d,p,k,s)
  paths,n=direct(d,p,k,s)
  if not (len(paths)==m and a['hits']==paths and b['hits']==paths):
   raise AssertionError((name,m,a['hits'],b['hits'],paths))
  rows.append(dict(name=name,sha256=sha(d),limits=[p,k,s],positive=len(paths),path_digest=sha(json.dumps(paths,sort_keys=True).encode()),physical_trials=n,ordinary_tested=b['metrics']['tested'],eb14_calls=a['metrics']['calls'],same=True))
 out=dict(engine=version,python=sys.version.split()[0],zlib=zlib.ZLIB_RUNTIME_VERSION,plain=b['version'],files={f:sha((HERE/f).read_bytes())for f in ['four.py','control.py','checks.py','baseline.exe','baseline.cpp']},rows=rows,tests=len(rows),positive_cases=sum(r['positive']>0 for r in rows),paths=sum(r['positive']for r in rows),tested=sum(r['physical_trials']for r in rows),passed=all(r['same']for r in rows))
 save(dst,out)
 print(out['tests'],out['positive_cases'],out['paths'],out['tested'],out['passed'])
if __name__=='__main__':
 check(__debug__,'use python without -O')
 run(*map(Path,sys.argv[1:]))