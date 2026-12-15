from graft import *
import json,collections,sys,os,time,statistics
P=Path(__file__).resolve().parent
root=P.parent.parent
def hd(d):return hashlib.sha256(d).hexdigest()
def extract(x):
 data=[]
 with (root/x["image"]).open("rb")as r:
  for a,l in x['runs']:r.seek(a);data.append(r.read(l))
 b=b"".join(data);assert len(b)==x['size']and hd(b)==x['sha256']and hd(plain(b))==x['output_sha256']
 return b
def suse(tag):
 path=next((root.parent/'回声桥四期/外部D').glob('openSUSE-'+tag+'*.inventory.json'))
 j=json.loads(path.read_text('utf8'))
 return [dict(x,image='../回声桥四期/外部D/'+j['image'],tag=tag,path=x['logical_file'])for x in j['entries']]
def pairs(a,b,limit=512*1024):
 d=defaultdict(list)
 for x in b:d[x['path']].append(x)
 return [(x,d[x['path']][0])for x in a if len(d[x['path']])==1 and x['output_sha256']!=d[x['path']][0]['output_sha256'] and 6000<=x['size']<=limit and d[x['path']][0]['size']<=limit]
def exp(left,right,cutlist=None):
 a=extract(left);b=extract(right);don=Donor(b)
 obs=[]
 if cutlist is None:cutlist=range(512,len(a)-519,512)
 for cut,ctx in contexts(a,cutlist):
  record=recover(a[:cut],a[cut+512:],512,don,ctx)
  allclaims=record.pop('claims')
  if allclaims:
   orig=a[cut:cut+512]
   ov=plain(a)
   record.update(wrong=[dict(detail=d,semantic=plain(a[:cut]+p+a[cut+512:])==ov,sha=hd(p))for p,d in allclaims.items()if p!=orig])
   details=allclaims.get(orig,[])
   if not details:
    obs.append(dict(at=cut,**record));continue
   m=len(zlib.decompressobj(31).decompress(a[:cut]))
   e=details[0]
   lo=e[1];n=sum(t[1]for t in don.t[bisect_left(don.starts,lo):bisect_left(don.starts,lo)+e[5]])
   record.update(detail=details,position=m,span=n,different=don.data[lo:lo+n]!=ov[m:m+n],absent=ov[m:m+n]not in don.data,old=a[cut:cut+512]in b)
  obs.append(dict(at=cut,**record))
 return obs
def summary(obs):
 return dict(n=len(obs),anchored=sum(r['anchors']>0 for r in obs),**{mode:sum(any(a[0]==mode for a in r.get('detail',[]))for r in obs)for mode in ['native','relocate','recent']},hit=sum('detail' in r for r in obs),wrong=sum(len(r.get('wrong',[]))for r in obs),absent=sum(r.get('absent',0)for r in obs),copy=sum(r.get('old',0)for r in obs))
if __name__=='__main__':
 pair=pairs(suse('12.2'),suse('11.4'));dest=Path(sys.argv[1])
 with dest.open('x',encoding='utf8')as f:
  for x,y in pair:
   print(x['name'],y['name'],flush=True)
   obs=exp(x,y)
   print(summary(obs),flush=True)
   print(json.dumps(dict(left=x,right=y,cases=obs),ensure_ascii=False),file=f,flush=True)