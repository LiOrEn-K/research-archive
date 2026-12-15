"""Same domain, different preparation of middle-page states.
Mode 0 still uses the shared final-stage solver; it is not the ordinary baseline."""
import ctypes as ct
from matched import Tight
from control import *
from checks import groups

MODES=[0,1,2,8,10,11,12,13,14]
def build():
 data=(HERE/'bound18.cpp').read_text()
 for a,b in [('||way!=14||','||way<0||'),('edge<=start+mid&&','edge<=off+left+G&&'),('     sets.add(h,ref.fin,edge-off,pos-8*off,total,d+off);','     sets.witness(c,off,edge-off-c);sets.add(h,ref.fin,edge-off,pos-8*off,total,d+off);')]:
  check(data.count(a)==1,a)
  data=data.replace(a,b)
 with (HERE/'ablation.cpp').open('xb')as f:f.write(data.encode())

class Variant(Tight):
 def __init__(self,api):
  super().__init__(api)
  self.real=ct.CDLL(str(HERE/'ablation.dll'))
  self.real.bound18.argtypes=self.dll.bound18.argtypes
  self.dll=self
  self.calls=0;self.logs=[]
 def bound18(self,*args):
  a=list(args);a[7]=self.mode
  return self.real.bound18(*a)
 def test(self,d,left,g1,mid,g2,span,mode):
  q=(d,left,g1,mid,g2,span)
  oracle,count=self.exact(d,left,g1,mid,g2)
  ref=None
  k=(self.calls+self.turn*4)%len(MODES)
  r=[]
  for m in MODES[k:]+MODES[:k]:
   self.mode=m
   st=time.perf_counter_ns();cpu=time.process_time_ns()
   result,mat=self.invoke(*q)
   cpu=time.process_time_ns()-cpu;ns=time.perf_counter_ns()-st
   check(mat==oracle and result['metrics']['tried']==count,('prefix disagreement',m,self.calls))
   if ref is None:ref=result
   else:check(result['hits']==ref['hits'],('result disagreement',m,self.calls))
   r.append(dict(mode=m,ns=ns,cpu_ns=cpu,**{j:result['metrics'][j]for j in ['tried','states','hop_tokens','resumed','paused','blocked','completed_after_pause','tokens','requests','loads','replays','conventional','edge_tokens','replayCount','done']}))
  self.logs.append(r);self.calls+=1
  return ref

def run(img,seed,home,resfile,out,turn):
 check(0<=turn<3 and not out.exists(),'round')
 r=load(resfile);pos,raw=capture(img,seed,r);p,k,s=r['limits']
 api,version=engine(home);check(version==r['engine'],'inputs')
 mode=Variant(api);mode.turn=turn
 built=0
 for name,d,x,y,z,m in groups():
  ref,_=direct(d,x,y,z)
  check(search(mode,0,d,x,y,z)['hits']==ref,'boundary '+name)
  built+=1
 print('verified fixtures',built,flush=True)
 mode.logs.clear();mode.calls=0
 got=search(mode,pos,raw,p,k,s,True)
 check(r['cases'][0]['hits']==got['hits'],'reported hits')
 check([q[:2]for q in r['cases'][0]['calls']]==[q[:2]for q in got['calls']],'calls')
 totals={m:Counter()for m in MODES}
 for row in mode.logs:
  check(sorted(a['mode']for a in row)==MODES,'methods')
  for entry in row:
   totals[entry['mode']].update({k:v for k,v in entry.items()if k!='mode'})
 for m,t in totals.items():print(m,round(t['ns']*1e-9,3),t['tried'],t['hop_tokens'],t['resumed'],flush=True)
 q=dict(turn=turn,source=sha(resfile.read_bytes()),engine=version,inputs={p:sha((HERE/p).read_bytes())for p in ['matched.py','ablation.py','ablation.cpp','ablation.dll','control.py','checks.py','four.py']},tests=built,hits=got['hits'],methods=MODES,passed=True,rows=mode.logs,totals=totals)
 save(out,q)
if __name__=='__main__':
 check(__debug__,'use python without -O')
 if sys.argv[1]=='build':build()
 else:run(*map(Path,sys.argv[1:6]),int(sys.argv[6]))