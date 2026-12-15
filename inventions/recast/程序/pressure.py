import re
from fresh import *
from simple2 import variants
def one(arg):
 x,y,ms,cases=arg;d=plain(extract(y));result=[]
 with (root/x['image']).open('rb',buffering=0)as w:
  md=verify_manifest(w,x,ms)
  for c in cases:
   b=physical(w,x['runs'],0,c);a=physical(w,x['runs'],c+512,x['size'])
   t=next(contexts(b,[c]))[1];seen=set();found=None
   begin=time.perf_counter()
   if t:
    p,H,h,m=t;keep=8*c-p
    for loc in list(dict.fromkeys(list(positions(H,d))+anchor(H,d))):
     part=d[loc:loc+6144]
     it=itertools.chain(variants(part),[(4,'roff',re.sub(rb'\\s[+-]?[0-9]',b'',part)),(4,'dot',re.sub(rb'\.\n',b'\n',part))])
     for tier,name,word in it:
      if word in seen:continue
      seen.add(word)
      o=closebit(transcribe(H,word,9),h,keep+4096,keep,int.from_bytes(b[p//8:],'little')>>(p%8),int.from_bytes(a[:8],'little'))
      if o and hashlib.md5(b+o[0]+a).hexdigest()==md:
       plain(b+o[0]+a)
       must(o[0]==physical(w,x['runs'],c,c+512));found=name;break
     if found:break
   result.append([c,len(seen),found,round(time.perf_counter()-begin,6)])
 return dict(path=x['path'],sha=x['sha256'],trials=result)
if __name__=='__main__':
 with concurrent.futures.ProcessPoolExecutor(6)as pool,open(sys.argv[1],'x',encoding='utf8')as w:
  for r in pool.map(one,dataset()):print(json.dumps(r,ensure_ascii=False),file=w,flush=True)