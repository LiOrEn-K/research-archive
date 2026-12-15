"""Reconstruct all phase branches, never pass truth to a kernel. Python 3.12 -B; no -O."""
from recheck import *
from time import perf_counter_ns as clock
from itertools import permutations
import sys,numpy as np,ctypes as ct
if not __debug__:raise RuntimeError('Disable -O')
core=ct.CDLL(str(D/'fair.dll')).strong
core.argtypes=slope.core.argtypes
original=slope.kernel
def fair(data,mode):
 q,l,source,n,H,s,seed,crc=data;delta=len(source)-n
 must(s.flags.c_contiguous and s.dtype==np.int32 and 1<=delta<=1536)
 out=np.empty(n+1,np.int32)
 k=core(n,delta,source,len(s),s.ctypes.data,H,len(H),seed,crc,out.ctypes.data,mode)
 must(0<=k<=n+1)
 return out[:k].tolist()
def series(fn,modes,loops,expected):
 ns={str(j):[]for j in modes}
 for r in range(loops):
  for j in modes[r%len(modes):]+modes[:r%len(modes)]:
   t=clock();got=fn(j);elapsed=clock()-t
   must(got==expected);ns[str(j)].append(elapsed)
 return ns
def allsearch(before,after,d,mode):
 try:
  slope.kernel=lambda data,_:fair(data,mode)
  return list(slope.run(before,after,d))
 finally:slope.kernel=original
def run(tag,out):
 pref='D11' if tag=='fresh'else 'J22'
 rows=readlog(D/(pref+'.jsonl'))
 total=0;count=0;start=clock()
 with open(out,'x',encoding='utf8')as f:
  for (x,y,m,po),row in zip(tasks(tag),rows,strict=True):
   must(x['sha256']==row['sha'])
   d=plain(extract(y))
   with (R/x['image']).open('rb',buffering=0)as w:
    for c,z in zip(po,row['items'],strict=True):
     must(c==z['c'])
     b=physical(w,x['runs'],0,c);a=physical(w,x['runs'],c+512,x['size'])
     ctx=next(slope.contexts(b,[c]))[1]
     obs=[]
     for data in slope.contexts_for_cut(b,a,d,ctx):
      q,l,src,n,H,s,seed,crc=data;gap=len(src)-n
      ref=original(data,2)
      for mode in (0,1,2,3):must(fair(data,mode)==ref)
      hit=any((q,l,gap,n)==(v['q'],v['l'],v['remove'],v['n']) and v['cut']in ref for v in z['fast'])
      ns=series(lambda j:fair(data,j),[0,1,2,3],12 if hit else 4,ref)
      obs.append(dict(q=q,l=l,delta=gap,n=n,t=len(s),hits=ref,exact=hit,ns=ns))
      total+=1
     must(bool(z['fast'])==any(v['exact'] for v in obs))
     # Include unsuccessful positions. Repeat on all of them, not only known successes.
     ref=list(slope.run(b,a,d))
     for mode in (1,2,3):must(allsearch(b,a,d,mode)==ref)
     end=series(lambda j:allsearch(b,a,d,j),[1,2,3],6 if z['fast']else 3,ref)
     print(json.dumps(dict(sha=x['sha256'],c=c,branches=obs,search=end)),file=f,flush=True)
     count+=1
     if not count%100:print(pref,count,total,round((clock()-start)*1e-9,1),flush=True)
 print(pref,'positions',count,'branches',total,'s',(clock()-start)*1e-9)
def readlog(f):
 return [json.loads(t)for t in f.read_text('utf8').splitlines()]
if __name__=='__main__':run(*sys.argv[1:])