"""Test-code falsification on an unchanged CC0 disk slice. No paths or hashes as solver input."""
import ctypes as ct,hashlib,sys,os,json,statistics,subprocess,time,zlib
from pathlib import Path
from pages import Pool,scan,H
from graph import Graph,lib,PAIRED,SKIP,piece
P=Path(__file__).resolve().parent
def exact():
 # fixed Huffman. Cover every address via distance 32768, then dist=1 overlap, 256 literals.
 bits=[]
 def val(v,n):bits.extend((v>>j)&1 for j in range(n))
 def code(v,n):bits.extend((v>>j)&1 for j in range(n-1,-1,-1))
 def sym(k):
  if k<144:code(k+48,8)
  elif k<256:code(k+256,9)
  elif k<280:code(k-256,7)
  else:code(k-280+192,8)
 val(3,3)
 for k in [285]*126+[284,257]:
  sym(k)
  if k==284:val(30,5)
  code(29,5);val(8191,13)
 sym(285);code(0,5)
 for k in range(256):sym(k)
 sym(256);bits.extend([0]*(-len(bits)%8))
 d=bytes(sum(x<<j for j,x in enumerate(bits[i:i+8])) for i in range(0,len(bits),8))
 ctrl=(bytes(32768),bytes([1])*32768)
 def decode(h):
  z=zlib.decompressobj(-15,zdict=h);out=z.decompress(d)
  assert z.eof and not z.unused_data and out==h+h[-1:]*258+bytes(range(256))
  return out
 rows={}
 for m,win in [('constant',ctrl),('naive',(PAIRED[0],bytes(i>>8 for i in range(32768)))),('skip',SKIP),('xor',PAIRED)]:
  a,b=map(decode,win)
  rows[m]=dict(unique=len(set(zip(*win))),alias=sum(x==y for x,y in zip(*win)),nonliteral=sum(x!=y for x,y in zip(a,b)))
  if m in ('skip','xor'):
   c=lib(m=='skip')
   pp=(ct.c_int*(len(a)*2))();n=c.build_index(a,b,None,len(a),pp,len(a))
   assert n==33026 and pp[:n*2:2]==list(range(n)) and pp[1:2*n:2]==list(range(32768))+[32767]*258
   assert piece(c,d,0,len(d)*8,1,win[0],len(a))==a
 return rows
def setup(path):
 pool=Pool(path)
 q=[r['at']for r in scan(pool)if r.get('at')and r['at'][3]==8 and r.get('error')=='no match']
 s,pos,h,me,C,N,crc,diff=max(q,key=lambda r:r[4])
 anchors=subprocess.run([str(P/'islands.exe'),path.name],cwd=path.parent,capture_output=True,check=True).stdout
 hits=[tuple(map(int,w.split()))for w in anchors.splitlines()]
 return hits,(pool,pos,C+h,h,C,N,crc,diff)
def case(hits,inputs,mode=3,hook=None,audit=False):
 g=Graph(hits,seal=mode,audit=audit);g.sample=hook
 t=time.perf_counter();got=list(g(*inputs));dt=time.perf_counter()-t
 return dict(mode=mode,seconds=dt,checked=audit,valid=[dict(sha=H(b),runs=chain)for b,chain in got],metrics=g.history[0])
def run(dst):
 rows=exact();print(rows,flush=True)
 hits,inp=setup(P/'relic128.raw');out=dict(exact=rows,relic=[])
 for j,order in enumerate(((3,4),(4,3),(3,4),(4,3),(4,3),(3,4))):
  both=[case(hits,inp,m,audit=(j==0))for m in order]
  a,b=both;assert a['valid']==b['valid'] and a['valid']and a['metrics']==b['metrics']
  for row in both:row['round']=j+1
  print(j+1,[(x['mode'],round(x['seconds'],3))for x in both],flush=True)
  out['relic'].extend(both);dst.with_suffix('.tmp').write_text(json.dumps(out,indent=1));dst.with_suffix('.tmp').replace(dst)
 inp[0].close()
if __name__=='__main__':
 if not __debug__:raise SystemExit('Use Python without -O.')
 run(Path(sys.argv[1]))