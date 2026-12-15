from lens import *
from multi import physical,verify_manifest
def work(args):
 x,y,manifest,po=args
 d=plain(extract(y));out=[];data=collections.Counter()
 with (root/x['image']).open('rb',buffering=0)as f:
  md5=verify_manifest(f,x,manifest)if manifest else None
  for c in po:
   before=physical(f,x['runs'],0,c);after=physical(f,x['runs'],c+512,x['size'])
   ctx=next(contexts(before,[len(before)]))[1]
   if not ctx:continue
   if not anchor(ctx[1],d):continue
   data['anchored']+=1
   stat=collections.Counter()
   candidates=list(solve(before,after,d,ctx,stat,True))
   data.update(stat)
   if not candidates:continue
   patch=physical(f,x['runs'],c,c+512)
   must(hd(before+patch+after)==x['sha256'])
   for packet,m in candidates:
    if md5:must((hashlib.md5(before+packet+after).hexdigest()==md5)==(patch==packet))
    out.append(dict(c=c,exact=patch==packet,digest=hd(packet),stat=stat,**m))
 return dict(path=x['path'],sha=x['sha256'],cases=len(po),counts=data,hits=out)
def jobs(tag,mode):
 manifests={(x['tag'],x['path']):x for f in ('留出','取样')for x in read(root/f/'manifests.json')}
 prev=collections.defaultdict(set)
 if mode=='dev':
  for r in map(json.loads,open('开发/试验/pre'+tag+'.jsonl',encoding='utf8')):prev[r['sha']].update(j[0]for j in r['rows']if j[2])
  fn={'deb10-deb12':'dev-full','deb12-deb13':'val','op':'op-full'}[tag]
  for r in map(json.loads,open('开发/试验/'+fn+'.jsonl',encoding='utf8')):prev[r['src']['sha256']].update(j['offset']for j in r['detail']if j['exact'])
 if mode=='miss':
  for r in map(json.loads,open(P.parent/'实测'/('all-'+tag+'.jsonl'),encoding='utf8')):prev[r['new']].update(j['c']for j in r['tests']if 'local'in j['methods'])
 for x,y in pairs(tag):
  tasks=[c for c in cuts(x,4 if mode=='four'else 0)if c not in prev[x['sha256']]]
  yield x,y,manifests[x['tag'],x['md5_path']]if tag!='op'else None,tasks
if __name__=='__main__':
 tag,mode,dst=sys.argv[1:4];t=time.perf_counter()
 with concurrent.futures.ProcessPoolExecutor(6)as pool,open(dst,'x',encoding='utf8')as w:
  stats=collections.Counter()
  for i,r in enumerate(pool.map(work,jobs(tag,mode))):
   print(json.dumps(r,ensure_ascii=False),file=w,flush=True)
   stats['tests']+=r['cases'];stats.update(r['counts'])
   for z in r['hits']:stats['bad'if not z['exact']else 'new'if z['unseen']else 'seen']+=1
   if not i%50:print(i,int(time.perf_counter()-t),stats,flush=True)
  print('end',round(time.perf_counter()-t,2),stats)