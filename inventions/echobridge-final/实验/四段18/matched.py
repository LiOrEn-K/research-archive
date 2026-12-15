"""Range-restricted EB14 with a record at every syntactically reachable third edge.
Compare a complete per-prefix matrix with Python's stock zlib before testing any
inference about missing paths. No per-prefix cache signatures are used as proof."""
import ctypes as ct
from control import *
from checks import groups
class Tight:
 def __init__(self,api):
  self.api=api;self.matrices=[]
  self.dll=ct.CDLL(str(HERE/'bound18.dll'))
  self.dll.bound18.argtypes=api.two.seek14.argtypes+[ct.POINTER(ct.c_int)]
 def invoke(self,d,left,g1,mid,g2,span):
  a=self.api.A;i=self.api.I
  stats=(i*len(self.api.names))();matrix=(a*(16*65))()
  cap=8192
  while True:
   out=(a*(cap*5))()
   n=self.dll.bound18(d,len(d),left,g1,mid,g2,span,14,512,stats,out,cap,matrix)
   if n!=-2:break
   cap*=2;check(cap<=262144,'too many answers')
  check(n>=0,'kernel failure '+str(n))
  metrics=dict(zip(self.api.names,stats))
  check(metrics['valid']+metrics['done']==n and metrics['tried']==metrics['loads']+metrics['replays'],'counter disagreement')
  hits=[]
  for j in range(n):
   c,g,u,h,z=out[5*j:5*j+5];y=c+g;t=y+u+h
   raw=d[:c]+d[y:y+u]+d[t:t+z];dec=zlib.decompressobj(31);payload=dec.decompress(raw,LIMIT+1)
   check(dec.eof and not dec.unused_data and not dec.unconsumed_tail and len(payload)<=LIMIT,'invalid reported result')
   hits.append(dict(cut=c,gap1=g,mid=u,gap2=h,suffix=z,size=len(raw),output_size=len(payload),sha256=sha(raw),output_sha256=sha(payload)))
  return dict(hits=hits,metrics=metrics),list(matrix)
 @staticmethod
 def exact(d,left,g1,mid,g2):
  # c denotes total physical length already chosen, in the band with gap 1 removed.
  # v enumerates gap 2, u denotes the length of piece 3. The matrix stores *all*
  # viable triples, not merely their total number.
  matrix=[0]*(16*65);z=zlib.decompressobj(31);n=len(d);count=0
  for c in range(G,left+1,G):
   try:z.decompress(d[c-G:c])
   except zlib.error:break
   if z.eof:break
   if c<=left-mid:continue
   for v in range(G,g1+1,G):
    if c+v+2*G>=n:break
    x=z.copy()
    for u in range(G,left+G-c+1,G):
     y=c+v+u
     if y+G>=n:break
     try:x.decompress(d[y-G:y])
     except zlib.error:break
     if x.eof:break
     matrix[(c//G)*65+v//G]|=1<<(u//G)
     count+=min(n-1-y,g2)//G
  return matrix,count
 def test(self,d,left,g1,mid,g2,span,mode):
  check(mode==14,'only 14')
  s=time.perf_counter_ns()
  reply,matrix=self.invoke(d,left,g1,mid,g2,span)
  t=time.perf_counter_ns()
  oracle,count=self.exact(d,left,g1,mid,g2)
  u=time.perf_counter_ns()
  if matrix!=oracle:
   raise ValueError(('different cut triples',left,mid,[(i,a,b)for i,(a,b)in enumerate(zip(matrix,oracle))if a!=b][:10]))
  check(count==reply['metrics']['tried'],'trial count')
  self.matrices.append([sha(bytes((ct.c_int*len(matrix))(*matrix))),sum(v.bit_count()for v in matrix),count,t-s,u-t])
  return reply
def run(img,seed,home,resfile,dest):
 check(not dest.exists(),'fresh destination')
 base=load(resfile)
 pos,raw=capture(img,seed,base);p,k,s=base['limits']
 api,version=engine(home)
 check(base['engine']==version,'changed source')
 controls=[]
 for name,d,a,b,c,m in groups():
  solver=Tight(api)
  primary=search(solver,0,d,a,b,c)
  ref,g=direct(d,a,b,c)
  check(primary['hits']==ref and len(ref)==m,'fixture '+name)
  controls.append(dict(name=name,geometric=g,hits=len(ref),matrix_count=len(solver.matrices),passed=True))
 print('manufactured',len(controls),flush=True)
 solver=Tight(api)
 real=search(solver,pos,raw,p,k,s,True)
 check(real['hits']==base['cases'][0]['hits'],'answers')
 check([t[:2]for t in real['calls']]==[t[:2]for t in base['cases'][0]['calls']],'first gap scope')
 check([t[2]for t in real['calls']]==[t[2]for t in solver.matrices],'per-call metrics')
 sums=[sum(t[j] for t in solver.matrices)for j in range(1,5)]
 check(real['metrics'].pop('eb14_trial_count_including_excess')==sums[1],'count')
 real['metrics'].update(full_third_edges=sums[0],terminal_choices=sums[1],dll_and_wrapper_ns=sums[2],comparison_ns=sums[3])
 record=dict(version=version,source=sha(resfile.read_bytes()),inputs={f:sha((HERE/f).read_bytes())for f in ['restrict.py','bound18.cpp','bound18.dll','matched.py','checks.py','control.py','four.py']},tests=controls,matrices=solver.matrices,case=real,passed=True)
 save(dest,record);print('all passed',real['metrics'])
if __name__=='__main__':
 check(__debug__,'use python without -O')
 run(*map(Path,sys.argv[1:]))