"""Benchmark without disk parsing; oracle includes every decoded byte, not just CRCs.
Run from the package. Branch 0 is ordinary zlib (one per history)."""
from compare4 import *
import ctypes as ct,statistics,collections,itertools,random
A=ct.c_int;B=ct.c_char_p;I=ct.c_int64;U=ct.c_uint
lib5=ct.CDLL(str(P/'project.dll'))
lib5.project_set.argtypes=[B,A,A,A,A,B,A,A,A,ct.POINTER(U),B,ct.POINTER(I),B]
def collect(dst):
 dst.mkdir(exist_ok=True,parents=True);rows=[]
 def save(i,j,final,raw,phase,stop,n,win):
  dat=b''.join(win);key=H(raw+dat)[:24]
  (dst/(key+'.w')).write_bytes(dat);(dst/(key+'.raw')).write_bytes(raw)
  rows.append(dict(image='RELIC',inode=0,gap=len(rows),key=key,window=dict(phase=phase,stop=stop,final=final,n=n,k=len(win),native_ix=list(range(len(win))))))
 hits,inp=setup(P/'relic128.raw');case(hits,inp,3,save);inp[0].close()
 return rows
def invoke(d,meta,w,mode,verify=False,reps=1):
 k=len(w)//32768;n=meta['n']
 assert len(w)==k*32768 and k>=1
 hashes=(U*k)();windows=ct.create_string_buffer(32768*k);counts=(I*8)()
 buf=ct.create_string_buffer(n*k)if verify else None
 args=(d,len(d),meta['phase'],meta['stop'],int(meta['final']),w,k,n,mode,hashes,windows,counts,buf)
 t=time.perf_counter_ns()
 for _ in range(reps):
  err=lib5.project_set(*args)
  if err:raise ValueError((err,len(d),mode,k,n,meta['stop']))
 dt=(time.perf_counter_ns()-t)/reps
 return (list(hashes),windows.raw,H(buf.raw)if verify else None),list(counts),dt
def natural(w):
 # Exact feasibility for two *actual* histories. Python int XOR builds the variation bitmap in C.
 import numpy as np
 x=np.frombuffer(w,dtype='u1').reshape(-1,32768)
 v=(x!=x[0]).any(axis=0);a=x[:,v];g=int(v.sum())
 if not g:return g,0,0,True,0
 if len(a)*g>50000000:raise ValueError('limit')
 rows=a.T.copy().view(dtype=f'V{len(a)}').reshape(-1)
 _,j=np.unique(rows,return_index=True);m=len(j)
 cols=a[:,j]
 high=min(int(np.bincount(u).max())for u in cols)
 if high>255:return g,m,high,False,0
 tried=0
 for i,t in enumerate(cols):
  if np.bincount(t).max()>255:continue
  for r in cols[i+1:]:
   tried+=1
   if (t==r).any():continue
   if len(np.unique(t.astype('u2')*256+r))==m:return g,m,high,True,tried
 return g,m,high,False,tried
def assay(e,cache,turns):
 meta=e['window'];ix=meta['native_ix']
 if len(ix)<3:return
 d=(cache/(e['key']+'.raw')).read_bytes();allw=(cache/(e['key']+'.w')).read_bytes()
 assert H(d+allw)[:24]==e['key']
 w=b''.join(allw[32768*i:32768*(i+1)]for i in ix)
 r={k:e[k] for k in ['image','inode','gap','key']}
 r.update(k=len(ix),n=meta['n'],final=meta['final'],raw=len(d),variation=natural(w))
 # Full, direct, custom and projections must agree in all bytes, every CRC and successor window.
 expected,c0,_=invoke(d,meta,w,0,True)
 counts=[c0]
 for m in range(1,6):
  v,c,_=invoke(d,meta,w,m,True)
  assert v==expected,(r,m)
  counts.append(c)
 assert counts[3][2]<=counts[2][2]and counts[3][5]==counts[4][5]
 r.update(counts=counts,hash=expected[2])
 sample=[[]for _ in counts]
 rd=random.Random(e['key'])
 seq=list(range(len(counts)));rd.shuffle(seq)
 for j in range(turns):
  q=seq[j%len(seq):]+seq[:j%len(seq)]
  for m in q:
   v,c,t=invoke(d,meta,w,m,False)
   assert v[:2]==expected[:2]and c==counts[m]
   sample[m].append(int(t))
 r.update(times=sample,median_ns=[statistics.median(v) for v in sample])
 return r
def run(cache,dst,turns,pats,relic=False):
 entries=collect(cache)if relic else []
 for p in pats:entries.extend(x for x in json.load(open(p))if x.get('key'))
 rows=[]
 for e in entries:
  r=assay(e,cache,turns)
  if r:
   rows.append(r)
   if len(rows)%10==0:print(len(rows),r['image'],r['gap'],flush=True)
   dst.with_suffix('.tmp').write_text(json.dumps(rows,separators=(',',':')))
   dst.with_suffix('.tmp').replace(dst)
 print(len(rows),'cohorts',sum(r['k']for r in rows),'histories',flush=True)
if __name__=='__main__':
 if not __debug__:raise SystemExit('Use Python without -O.')
 run(Path(sys.argv[1]),Path(sys.argv[2]),int(sys.argv[3]),[v for v in sys.argv[4:]if v!='--relic'],'--relic'in sys.argv)
