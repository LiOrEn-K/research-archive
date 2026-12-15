"""All scores use an exact physical run sequence and SHA, excluding trailing cluster slack."""
from pathlib import Path
import json,statistics
p=Path(__file__).resolve().parent
def read(k):return json.loads((p/k).read_text('utf8'))
def key(h,r,n):
 t=[list(x) for x in r];t[-1][1]-=sum(b for a,b in t)-n
 assert t[-1][1]>0
 return h,tuple(map(tuple,t))
def scores():
 fields=('direct','split','graph','union-direct','union-split','union-graph')
 summary={};allref=set();joined={k:set() for k in fields}
 for image,ref in read('RELIC/all_a.json').items():
  gt={key(x['sha256'],x['extents'],x['size']):x['file_id'] for x in ref['results'] if x['intact']}
  frag={k for k in gt if len(k[1])>1};summary[image]={}
  allref.update((image,k)for k in gt)
  for m in fields:
   r=read('records/'+image+'-'+m+'.json')
   out=r.get('found',r.get('combined'))
   got={(x['sha'],tuple(map(tuple,x['runs'])))for x in out if x.get('sha')}
   joined[m].update((image,k)for k in got)
   summary[image][m]=[len(gt),len(got & gt.keys()),len(frag & got),len(got-gt.keys()),sorted(gt[k]for k in frag-got)]
 summary['all']={m:dict(exact=len(allref&v),frag=sum(len(k[1])>1 for label,k in allref&v),unmatched=len(v-allref))for m,v in joined.items()}
 for g in ['dev','hold']:
  gt={key(x['sha'],[(c*4096,b*4096)for a,b,c in x['runs']],x['size'])for x in read('sparse/'+g+'.json')if 'runs' in x}
  for k in [g+'-direct',g+'-split',g]:
   got={(x['sha'],tuple(map(tuple,x['runs'])))for x in read('records/'+k+'.json')['found']if x.get('runs')}
   summary[k]=dict(all=len(gt),fragmented=sum(len(x[1])>1 for x in gt),exact=len(gt&got),frag=sum(len(x[1])>1 for x in gt&got),unmatched=len(got-gt))
 first={x['sha']for x in read('records/first-hold.json')['found']if 'sha' in x}
 summary['first_hold_sha_only']=dict(cnt=len(first),frag=sum(h in first and len(r)>1 for h,r in gt),unmatched=len(first-{h for h,r in gt}))
 for m in range(4):
  q=[x for x in read('records/bench.json')if x['mode']==m]
  summary['mode'+str(m)]=dict(seconds=statistics.median(i['seconds'] for i in q),part_bytes=q[0]['metrics']['part_bytes'],replays=q[0]['metrics']['checks'])
 return summary
if __name__=='__main__':print(json.dumps(scores(),indent=1))

