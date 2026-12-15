from bench import *
import suffix
def one(args):
 x,y,cuts=args
 a=extract(x);b=extract(y);data=plain(b);out=[];n=0
 for cut,ctx in contexts(a,cuts):
  n+=1
  for patch,meta in suffix.candidates(a[:cut],a[cut+512:],data,ctx):
   out.append(dict(cut=cut,exact=patch==a[cut:cut+512],**meta))
 return [x['path'],n,out]
if __name__=='__main__':
 tag,dst=sys.argv[1:3]
 prior={'op':'op-full','deb10-deb12':'dev-full','deb12-deb13':'val'}[tag]
 prev={q['src']['sha256']:{r['offset']for r in q['detail']if r['exact']}for l in open('开发/试验/'+prior+'.jsonl',encoding='utf8')if(q:=json.loads(l))}
 for l in open('开发/试验/pre'+tag+'.jsonl',encoding='utf8'):
  r=json.loads(l);prev[r['sha']].update(v[0]for v in r['rows']if v[2])
 tasks=[(x,y,[c for c in cuts(x,0) if c not in prev[x['sha256']]])for x,y in pairs(tag)]
 with concurrent.futures.ProcessPoolExecutor(6)as pool,open(dst,'x',encoding='utf8')as w:
  n=ok=mod=bad=0
  for i,r in enumerate(pool.map(one,tasks)):
   print(json.dumps(r),file=w,flush=True);n+=r[1]
   for m in r[2]:
    ok+=m['exact'];bad+=not m['exact'];mod+=m['exact']and m['changed']>0
   if i%20==0:print(i,n,ok,mod,bad,flush=True)
  print('done',n,ok,mod,bad)