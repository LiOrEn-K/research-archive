"""Uniform serial competitor on the F2 pair grid. Known post-development text rules."""
from prospect import stock,physical,verify_manifest,extract,plain,hd,must,collections,concurrent,sys,time,root,json
from multi import resolve
import re
def ctrl(job):
 x,y,m,offsets=job
 d=plain(extract(y))
 sources={'original':d}
 for name,a,b in [('space',br'[ \t]+(?=\n)',b''),('dot',br'\.\n',b'\n'),('paragraph',br'\n\.PP\n',b'\n.P\n'),('apostrophe',br"\\'",b"'")]:
  s=re.sub(a,b,d)
  if s not in sources.values():sources[name]=s
 runs=x['runs']
 wins=[];num=0
 with (root/x['image']).open('rb',buffering=0)as w:
  key=verify_manifest(w,x,m)
  for a in offsets:
   seq=[physical(w,runs,0,a),physical(w,runs,a+512,a+1024),physical(w,runs,a+1536,x['size'])]
   for name,old in sources.items():
    trial,log=resolve(seq,[512,512],old,key);num+=1
    if trial:
     must(trial==physical(w,runs,0,x['size']) and hd(trial)==x['sha256'])
     wins.append([a,name]);break
 return dict(sha=x['sha256'],offsets=offsets,trials=num,wins=wins)
if __name__=='__main__':
 tag,fn=sys.argv[1:]
 tasks=sorted(stock(tag),key=lambda z:-z[0]['size']);t0=time.perf_counter()
 n=h=0
 with concurrent.futures.ProcessPoolExecutor(7)as pool,open(fn,'x')as w:
  for i,r in enumerate(pool.map(ctrl,tasks)):
   n+=len(r['offsets']);h+=len(r['wins'])
   print(json.dumps(r),file=w,flush=True)
   if not i%250:print(i,n,h,round(time.perf_counter()-t0,2),flush=True)
 print('end',n,h,round(time.perf_counter()-t0,2))