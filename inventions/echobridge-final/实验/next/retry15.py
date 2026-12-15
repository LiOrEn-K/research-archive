"""Exploratory retest on all remaining two-run heads after field15, no inventory.
Gap 8 MiB / first 128 KiB / tail 256 KiB. Plain mode included in the identical domain."""
from seek import *
def run(img,folder):
 q=json.loads((folder/'kde32_one.json').read_text());x=json.loads((folder/'kde32_two.json').read_text());l=json.loads((folder/'kde32_long.json').read_text())
 ok={r['pos']for g in (q,x)for r in g['cases']if r['runs'][0]['hits']}
 ok.update(r['pos']for r in l['experiments'][0]['cases']if r['hits'])
 seq=[r['pos']for r in q['cases']if r['pos']not in ok]
 paths=[]
 with img.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as d:
  assert H(d)==q['sha256']==l['digest']
  lim=(131072,8388608,262144)
  for j,p in enumerate(seq):
   data=d[p:p+sum(lim)]
   runs=[trial(data,*lim,m,512)for m in ((3,0)if j%2==0 else (0,3))]
   assert all((v['hits'],v['metrics']['tried'])==(runs[0]['hits'],runs[0]['metrics']['tried'])for v in runs)
   paths.append(dict(pos=p,runs=runs,same=True))
   print(p,runs[0]['metrics']['tried'],len(runs[0]['hits']),flush=True)
  save(folder/'kde32_extended.json',dict(hash=q['sha256'],limits=lim,order='30',expected=len(seq),cases=paths))
if __name__=='__main__':
 if not __debug__:raise SystemExit('Run without -O')
 run(*map(Path,sys.argv[1:]))