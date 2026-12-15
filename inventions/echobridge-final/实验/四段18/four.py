"""One extra forward gap followed by an unchanged EB14 two-gap engine.
Neither directory metadata, an inventory nor example paths are used in the search.
Windows x64, CPython >=3.11. Only named input files are read.
"""
import hashlib, json, sys, time, zlib, ctypes as ct, itertools
from pathlib import Path
from collections import Counter
P=Path(__file__).resolve().parent
G=4096
LIMIT=1<<28
def sha(buf):return hashlib.sha256(buf).hexdigest()
def load(p):return json.loads(p.read_text('utf-8-sig'))
def check(ok,desc):
 if not ok:raise ValueError(desc)
def save(p,row):
 tmp=p.with_suffix('.tmp')
 with tmp.open('x',encoding='utf8')as f:json.dump(row,f,indent=1)
 tmp.replace(p)
def seeds(folder,prefix='kde12'):
 paths=[folder/(prefix+'_'+s+'.json')for s in ['one','two','long']]
 one,two,long=map(load,paths)
 def misses(res):
  for e in res['cases']:
   check(e['same']and all(r['hits']==e['runs'][0]['hits']for r in e['runs']),"methods disagree")
  return [e['pos']for e in res['cases'] if not e['runs'][0]['hits']]
 enc=one['sha256']
 check(len(one['cases'])==one['failed']==len(set(e['pos']for e in one['cases'])),'partial first stage')
 check(enc==long['digest']and sha(paths[0].read_bytes())==two['src'],'input identity')
 failed=misses(one)
 check(failed==two['positions']==[e['pos']for e in two['cases']],'two skip scope')
 rest=misses(two)
 a,b=long['experiments']
 check([r['pos']for r in a['cases']]==failed and [(e['pos'],e['hits'])for e in a['cases']]==[(e['pos'],e['hits'])for e in b['cases']],'long scope')
 solved={e['pos']for e in a['cases']if e['hits']}
 return enc,[p for p in rest if p not in solved],{p.name:sha(p.read_bytes())for p in paths}
def lens(maxp,gap,span):
 check(3<=maxp<=16 and 1<=gap<=64 and 1<=span<=64*G,'limits')
 return (maxp+3*gap)*G+span
def engine(home):
 sys.dont_write_bytecode=True
 sys.path.insert(0,str(home.resolve()))
 import batch14
 check(batch14.P.resolve()==home.resolve(),'wrong engine')
 names=['batch14.py','batch14.dll','batch14.cpp','seek.py','seek.dll','codebook.hpp']
 return batch14,{f:sha((home/f).read_bytes()) for f in names}
def extent(pos,a,d,b,e,c,f,z):
 return [[pos,a],[pos+a+d,b],[pos+a+d+b+e,c],[pos+a+d+b+e+c+f,z]]
def details(pos,data,tuple7):
 runs=extent(0,*tuple7)
 raw=b''.join(data[p:p+n]for p,n in runs)
 check(len(raw)==sum(l for _,l in runs),'truncated')
 x=zlib.decompressobj(31);out=x.decompress(raw,LIMIT+1)
 check(x.eof and not x.unused_data and not x.unconsumed_tail and len(out)<=LIMIT,'gzip check failed')
 return dict(runs=extent(pos,*tuple7),size=len(raw),output_size=len(out),sha256=sha(raw),output_sha256=sha(out))
def search(api,pos,data,maxp,gap,span,progress=False,mode=14):
 need=lens(maxp,gap,span);data=data[:need]
 counted=Counter();hits=[];history=[]
 # a and d count pages. The first page after the jump has to decode
 # completely, before any legal second cut. Any failure is definitive.
 z=zlib.decompressobj(31)
 start=time.perf_counter()
 for a in range(1,maxp-1):
  u=a*G
  try:z.decompress(data[u-G:u])
  except zlib.error:break
  if z.eof or len(data)<=u:break
  for d in range(1,gap+1):
   v=u+d*G
   if v+4*G>=len(data):continue
   counted['first_jumps']+=1
   q=z.copy()
   try:q.decompress(data[v:v+G])
   except zlib.error:continue
   if q.eof:continue
   # Virtual stream: one skipped gap removed. An admissible second cut
   # must follow the first one strictly. The two-gap call also evaluates
   # some out-of-domain paths. They are filtered before inclusion.
   row=api.test(data[:u]+data[v:],(maxp-1)*G,gap*G,(maxp-a-1)*G,gap*G,span,mode)
   counted['calls']+=1
   counted['eb14_trial_count_including_excess']+=row['metrics']['tried']
   counted['eb14_outputs']+=len(row['hits'])
   history.append([a,d,row['metrics']['tried'],len(row['hits'])])
   for hit in row['hits']:
    cut=hit['cut'];third=hit['mid']
    if cut<u+G or cut+third>maxp*G:continue
    path=(u,d*G,cut-u,hit['gap1'],third,hit['gap2'],hit['suffix'])
    check(all(x>0 and x%G==0 for x in path[:6])and all(g<=gap*G for g in path[1:6:2])and 0<path[-1]<=span,'outside')
    found=details(pos,data,path)
    check(all(hit[k]==found[k]for k in ['size','sha256','output_size','output_sha256']),'hash mismatch')
    hits.append(found)
  if progress:print(a,dict(counted),len(hits),round(time.perf_counter()-start,2),flush=True)
 check(len(hits)==len(set(str(h['runs'])for h in hits)),'duplicate reports')
 return dict(pos=pos,band_sha256=sha(data),hits=sorted(hits,key=lambda h:h['runs']),metrics=dict(counted),calls=history,seconds=time.perf_counter()-start)
def run(img,seed,home,dest,maxp=16,gap=64,span=262144):
 if dest.exists():raise FileExistsError(dest)
 api,versions=engine(home)
 need=lens(maxp,gap,span)
 enc,starts,up=seeds(seed)
 with img.open('rb')as f:
  check(hashlib.file_digest(f,'sha256').hexdigest()==enc,'wrong disk')
  report=dict(image=img.name,sha256=enc,heads=starts,source=up,engine=versions,self_sha256=sha(Path(__file__).read_bytes()),limits=[maxp,gap,span],mode=14,cases=[])
  for p in starts:
   f.seek(p);raw=f.read(need)
   print('scan',p,len(raw),flush=True)
   report['cases'].append(search(api,p,raw,maxp,gap,span,True))
  save(dest,report)
if __name__=='__main__':
 check(__debug__,'use python without -O')
 run(*map(Path,sys.argv[1:5]),*map(int,sys.argv[5:]))