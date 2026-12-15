"""Time each mode on the largest initially unresolved DEFLATE member with fixed endpoints.
The edges/routes are rediscovered on every run. Hash is checked only after reconstruction."""
import sys,json,time,subprocess
from pathlib import Path
from pages import Pool,build,directory,H,scan
from graph import Graph,DICTS
def bench(path,out):
 p=Pool(path);path=Path(path).resolve()
 q=[r['at'] for r in scan(p) if r.get('at') and r['at'][3]==8 and r.get('error')=='no match']
 s,pos,h,me,C,N,crc,diff=max(q,key=lambda r:r[4])
 print('workload',C,N)
 anchors=subprocess.run([str(Path(__file__).with_name("islands.exe").resolve()),path.name],cwd=path.parent,capture_output=True,check=True).stdout
 hits=[tuple(map(int,w.split())) for w in anchors.splitlines()]
 scores=[]
 for turn,order in enumerate(((0,1,2,3),(1,3,0,2),(2,0,3,1),(3,2,1,0))):
  for mode in order:
   g=Graph(hits,seal=mode)
   t=time.perf_counter();got=list(g(p,pos,C+h,h,C,N,crc,diff));seconds=time.perf_counter()-t
   result=dict(turn=turn+1,mode=mode,seconds=seconds,valid=[H(b[h:]) for b,chain in got],metrics=g.history[0])
   scores.append(result);print(turn+1,mode,round(seconds,4),len(got),flush=True)
   Path(out).write_text(json.dumps(scores,indent=1),'utf8')
 p.close()
if __name__=='__main__':bench(sys.argv[1],sys.argv[2])