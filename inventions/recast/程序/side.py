from bench import *
import suffix
def do(task):
 x,y=task;a=extract(x);d=plain(extract(y))
 ans=[]
 for cut,ctx in contexts(a,cuts(x,4)):
  hits=[]
  for patch,meta in suffix.candidates(a[:cut],a[cut+512:],d,ctx):
   eq=patch==a[cut:cut+512]
   assert eq==(hashlib.md5(a[:cut]+patch+a[cut+512:]).hexdigest()==x['md5_expected'])
   hits.append(dict(exact=eq,digest=hd(patch),**meta))
  ans.append([cut,hits])
 return dict(path=x['path'],new=x['sha256'],tests=ans)
if __name__=='__main__':
 tag,dst=sys.argv[1:3]
 with concurrent.futures.ProcessPoolExecutor(4)as pool,open(dst,'x',encoding='utf8')as w:
  for i,r in enumerate(pool.map(do,pairs(tag))):
   print(json.dumps(r,ensure_ascii=False),file=w,flush=True)
   if not i%50:print(i,flush=True)