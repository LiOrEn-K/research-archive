from duplex import *
from twotest import targets
from sweep import jobs
from fresh import dataset
def studies():
 for tag in ('dev','fresh','focal-noble'):
  if tag=='dev':
   lookup={x['sha256']:(x,y,m)for x,y,m,_,_ in targets()}
   path=P.parent/'实测/D2.jsonl'
  else:
   lookup={x['sha256']:(x,y,m)for x,y,m,_ in (dataset()if tag=='fresh'else jobs(tag,'four'))}
   path=P.parent/'实测'/('F2-'+tag+'.jsonl')
  for r in map(json.loads,open(path,encoding='utf8')):
   for hit in r['hits']:
    if hit['exact']:
     yield tag,(*lookup[r['sha']],*hit.get('cuts',r.get('cuts'))),hit
if __name__=='__main__':
 with open(sys.argv[1],'x',encoding='utf8')as w:
  for i,(tag,a,z) in enumerate(studies()):
   r=inspect(a,z,int(sys.argv[2]))
   print(json.dumps(dict(tag=tag,**r),ensure_ascii=False),file=w,flush=True)
   print(i,tag,r['path'][-24:],r['metrics'][:2],r['distinct'],*[round(n*1000,2)for n in r['median_s']],flush=True)