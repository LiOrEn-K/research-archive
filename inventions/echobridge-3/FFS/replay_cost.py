"""Post-hoc ablation for the multi-route subset only; do not tune on held-out timing.
Run after sector.py. Rebuild every branch prefix, preserving search order and pruning.
"""
from pathlib import Path
import sys,hashlib,json,time
import sector
def direct():
 # Same trusted source, changing just the state-reuse operation. No external input is executed.
 src=Path(sector.__file__).read_text('utf-8-sig')
 term="t=seed.copy();trail="
 assert src.count(term)==1
 # Other than replaying a previously validated prefix, pruning is left unchanged.
 import types
 from importlib import util
 path=Path(__file__).with_name('rebuild.py')
 if src.replace(term,"t=State();t.feed(prefix+l[:k]);trail=")!=path.read_text('utf-8-sig'):raise RuntimeError("ablation does not match")
 import rebuild
 return rebuild.solve
def bench(path):
 no=direct()
 d=bytearray(Path(path).read_bytes())
 a,b,f=sector.layout(d)
 eligible=json.loads(Path(__file__).with_name('sector'+Path(path).stem[-2:]+'.json').read_text('utf-8-sig'))
 assert hashlib.sha256(d).hexdigest()==eligible['image_sha256']
 tests=[r for r in eligible['runs'] if r.get('divergent')]
 out=[]
 for j,case in enumerate(tests):
  p=case['start'];at=case['offset'];old=d[at:at+512];d[at:at+512]=b'\xff'*512
  rec=dict(start=p,sector=case['sector'],offset=at)
  pairs=[('reuse',sector.solve),('rebuild',no)]
  try:
   for mode,fn in (pairs if j%2 else pairs[::-1]):
    t=time.perf_counter();rep=fn(d,p);rec[mode]=time.perf_counter()-t
    assert all(case[k]==v for k,v in json.loads(json.dumps(rep)).items())
   rec['sha256']=case.get('sha256')
   rec['tested']=case.get('tested')
   print(p,rec['reuse'],rec['rebuild'],file=sys.stderr,flush=True)
  finally:d[at:at+512]=old
  out.append(rec)
 return out
if __name__=='__main__':print(json.dumps(bench(sys.argv[1]),indent=1))

