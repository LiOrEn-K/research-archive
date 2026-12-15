"""Complete the 32 non-overlapping first-gap residue domains. No stopping at the first hit."""
from concurrent.futures import ThreadPoolExecutor,as_completed
from control import *
def run(img,seed,resfile,out,threads):
 out.mkdir(exist_ok=True,parents=True)
 dst=out/'baseline_all.json'
 check(not dst.exists(),'fresh destination')
 result=load(resfile);pos,raw=capture(img,seed,result)
 source=sha(resfile.read_bytes());exe=sha((HERE/'baseline.exe').read_bytes())
 p,k,s=result['limits'];check((p,k,s)==(16,64,262144),'limits')
 def path(i):return out/('sample%02d.json'%i)
 def one(i):
  if not path(i).exists():segment(img,seed,resfile,path(i),32,i)
  row=load(path(i))
  check((row['modulus'],row['r'],row['source'],row['exe'],row['limits'],row['pos'],row['band'],row['passed'])==(32,i,source,exe,[p,k,s],pos,sha(raw),True),'wrong sample')
  check(row['geometric']==geometric(p,k)//32,'geometry')
  return row
 start=time.perf_counter();prior=[i for i in range(32)if path(i).exists()]
 rows={}
 with ThreadPoolExecutor(max_workers=threads)as pool:
  jobs={pool.submit(one,i):i for i in range(32)}
  for f in as_completed(jobs):
   rows[jobs[f]]=f.result()
   print('complete',len(rows),round(time.perf_counter()-start,2),flush=True)
 check(len(rows)==32,'missing sample')
 counts={}
 for j,key in enumerate(KEYS):
  vals=[rows[i]['metrics'][key]for i in range(32)]
  if j<7:check(len(set(vals))==1,'prefix drift')
  counts[key]=vals[0]if j<7 else sum(vals)
 check(counts['third_edges']==counts['selected_edges']and counts['tested']==counts['viable_trials']==k*counts['third_edges'],'coverage')
 hits=sorted([h for i in range(32)for h in rows[i]['hits']],key=lambda h:h['runs'])
 check(hits==result['cases'][0]['hits'],'path disagreement')
 save(dst,dict(source=source,exe=exe,runner=sha(Path(__file__).read_bytes()),files={path(i).name:sha(path(i).read_bytes())for i in range(32)},image=result['sha256'],pos=pos,limits=[p,k,s],geometric=geometric(p,k),metrics=counts,hits=hits,passed=True,earlier=prior,threads=threads,last_wall=time.perf_counter()-start))
 print('all passed',counts,flush=True)
if __name__=='__main__':
 check(__debug__,'use python without -O')
 run(*map(Path,sys.argv[1:5]),int(sys.argv[5]))