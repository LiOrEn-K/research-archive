from inventory import *
from bridge import solve
import concurrent.futures
def pairs_new(group):
 if group=='op':return pairs(suse('12.2'),suse('11.4'))
 a,b=group.split('-');j=json.loads((root/'取样/index.json').read_text('utf8'))
 seen=set();o=[]
 for x,y in pairs([x for x in j if x['tag']==b],[x for x in j if x['tag']==a],1<<20):
  if x['sha256']in seen:continue
  seen.add(x['sha256']);o.append((x,y))
 return o

def assess(data):
 x,y,cuts,modes=data
 a=extract(x);b=extract(y);don=Donor(b)
 detail=[];total=0;anchored=0;stats=collections.Counter();full=plain(a)
 if cuts is None:cuts=list(range(512,len(a)-519,512))
 for cut,ctx in contexts(a,cuts):
  total+=1
  r=solve(a[:cut],a[cut+512:],512,don,ctx,modes)
  if r.get('anchors'):anchored+=1
  if 'metrics'in r:stats.update(r['metrics'])
  for payload,entries in r['claims'].items():
   eq=payload==a[cut:cut+512]
   fullsame=eq or plain(a[:cut]+payload+a[cut+512:])==full
   if x.get('md5_expected'):
    ok=hashlib.md5(a[:cut]+payload+a[cut+512:]).hexdigest()==x['md5_expected']
    assert ok==eq
   m=ctx[3];j=bisect_left(don.starts,entries[0][1]);n=sum(t[1]for t in don.t[j:j+entries[0][5]])
   detail.append(dict(offset=cut,codes=entries,exact=eq,semantic=fullsame,span=n,unique_text=full[m:m+n]not in don.data,plain_start=m,copy=payload in b,sector_sha=hd(payload)))
 assert len(cuts)==total
 return dict(src=x,donor=y,tests=total,anchors=anchored,stats=stats,detail=detail)
def aggregate(records):
 c=collections.Counter();z=collections.Counter();groups=collections.Counter()
 for o in records:
  c['files']+=1;c['tests']+=o['tests'];c['anchors']+=o['anchors'];z.update(o['stats'])
  for row in o['detail']:
   if not row['exact']:
    c['wrong']+=1;c['wrong_text']+=not row['semantic'];continue
   modes=set(e[0]for e in row['codes']);c['union']+=1
   for m in modes:c[m]+=1
   c['not_in_donor']+=row['unique_text'];c['copy']+=row['copy']
   if modes=={'cut'}:
    c['extra']+=1;c['new_text']+=row['unique_text'];groups[o['src']['path']]+=1
    for r in row['codes'][:1]:
     if r[-1]:c['pivot'+str(r[-1][1])]+=1
 return c,z,groups
if __name__=='__main__':
 group,dst=sys.argv[1:3]
 mode=('native','relocate','recent','fallback','context','cut')
 seq=pairs_new(group);part=sys.argv[3]if len(sys.argv)>3 else 'full'
 jobs=[];records=[]
 if part=='hard':
  oracle={r['path']:[c['cut']for c in r['cases']if c['absent']and not c['mis']] for s in Path('开发/试验/'+('op1' if group=='op' else'dev1')+'.jsonl').read_text('utf8').splitlines()if(r:=json.loads(s))}
 for x,y in seq:
  if part=='hard' and not oracle.get(x['path']):continue
  jobs.append((x,y,oracle[x['path']]if part=='hard' else None,mode))
 with open(dst,'x',encoding='utf8')as f,concurrent.futures.ProcessPoolExecutor(6)as pool:
  for j,r in enumerate(pool.map(assess,jobs)):
   print(json.dumps(r,ensure_ascii=False),file=f,flush=True);records.append(r)
   if j%50==0:print(j,len(jobs),r['src']['path'],flush=True)
 c,z,groups=aggregate(records);print(c,z,groups.most_common(6))
