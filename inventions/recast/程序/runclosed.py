from prospect import stock
from twotest import targets
from closed import *
def tasks(tag):
 if tag=='dev':return list(targets())
 idx={x['sha256']:(x,y,m)for x,y,m,po in stock(tag)}
 data=list(map(json.loads,open(P.parent/'实测'/('F2-'+tag+'.jsonl'),encoding='utf8')))
 # Re-evaluate every F2 hit plus equally many nonhits with the most pair matches.
 selected={(r['sha'],h['cuts'][0])for r in data for h in r['hits']}
 pos=list(sorted(selected))
 neg=[]
 for r in sorted(data,key=lambda r:-r['stats'].get('crc_pairs',0)):
  for c in r['offsets']:
   if (r['sha'],c)not in selected:
    neg.append((r['sha'],c));break
  if len(neg)==len(pos):break
 return [(*idx[d],u,u+1024)for d,u in pos+neg]
def test(t):
 x,y,m,a,b=t
 with (root/x['image']).open('rb',buffering=0)as w:
  md=verify_manifest(w,x,m);d=plain(extract(y))
  raw=physical(w,x['runs'],0,a);mid=physical(w,x['runs'],a+512,b);post=physical(w,x['runs'],b+512,x['size'])
  st=collections.Counter();now=time.perf_counter()
  vals=list(dual(raw,mid,post,d,st))
  elapsed=time.perf_counter()-now
  truth=physical(w,x['runs'],0,x['size']);must(hd(truth)==x['sha256'])
  hs=[]
  for (p,q),info in vals:
   z=raw+p+mid+q+post;ok=hashlib.md5(z).hexdigest()==md
   must(ok==(z==truth));hs.append(dict(ok=ok,**info))
  return dict(sha=x['sha256'],path=x['path'],cuts=[a,b],stats=st,secs=elapsed,hits=hs)
if __name__=='__main__':
 with concurrent.futures.ProcessPoolExecutor(7)as pool,open(sys.argv[1],'x',encoding='utf8')as w:
  for tag in ('fresh','focal-noble','dev'):
   for i,z in enumerate(pool.map(test,tasks(tag))):
    print(json.dumps(dict(tag=tag,**z),ensure_ascii=False),file=w,flush=True)
    print(tag,i,round(z['secs'],2),z['stats'].get('joins'),len(z['hits']),flush=True)