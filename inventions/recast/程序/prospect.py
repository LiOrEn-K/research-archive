from twotest import *
from fresh import dataset
from sweep import jobs
def run(args):
 x,y,m,idx=args
 d=plain(extract(y));out=[];total=collections.Counter()
 with (root/x['image']).open('rb',buffering=0)as w:
  md=verify_manifest(w,x,m)
  for a in idx:
   b=a+1024
   pre=physical(w,x['runs'],0,a);mid=physical(w,x['runs'],a+512,b);post=physical(w,x['runs'],b+512,x['size'])
   st=collections.Counter()
   trials=list(dual(pre,mid,post,d,st))
   total.update(st);total['tested']+=1
   if st['joins']:total['active']+=1
   if st['joins']>=45000:total['capped']+=1
   if trials:
    truth=physical(w,x['runs'],0,x['size']);must(hd(truth)==x['sha256'])
    for (p,q),z in trials:
     trial=pre+p+mid+q+post
     ok=hashlib.md5(trial).hexdigest()==md
     must(ok==(trial==truth))
     out.append(dict(cuts=[a,b],exact=ok,stats=st,**z))
 return dict(path=x['path'],sha=x['sha256'],offsets=idx,stats=total,hits=out)
def stock(tag):
 for x,y,m,po in (dataset() if tag=='fresh' else jobs(tag,'four')):
  r=cuts(x,0)[:-2]
  if len(r)>110:
   r=sorted(sorted(r,key=lambda c:hd(('bridge/'+x['path']+'#'+str(c)).encode()))[:110])
  for i in range(0,len(r),10):yield x,y,m,r[i:i+10]
if __name__=='__main__':
 tag,filename=sys.argv[1:]
 tasks=list(stock(tag));tasks.sort(key=lambda w:-w[0]['size'])
 print(tag,len(tasks),sum(len(z[-1])for z in tasks),flush=True)
 S=collections.Counter();ts=time.perf_counter()
 with concurrent.futures.ProcessPoolExecutor(8)as pool,open(filename,'x',encoding='utf8')as w:
  for i,r in enumerate(pool.map(run,tasks)):
   print(json.dumps(r,ensure_ascii=False),file=w,flush=True)
   S.update(r['stats']);S['hits']+=len(r['hits'])
   if not i%100:print(i,round(time.perf_counter()-ts),S['tested'],S['hits'],flush=True)
 print('done',round(time.perf_counter()-ts,2),S)