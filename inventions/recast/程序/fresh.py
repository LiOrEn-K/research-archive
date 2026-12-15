from sweep import *
def dataset():
 old={x['path']:x for x in read(root/'取样/index.json')if x['tag']=='deb10'}
 seen={x['sha256']for b in ('取样','留出') for x in read(root/b/'index.json')}
 manifest={x['path']:x for x in read(root/'外检/manifests.json') if x['tag']=='fresh'}
 for x in read(root/'外检/index.json'):
  y=old.get(x['path'])
  if x['tag']!='fresh' or not y or x['sha256']in seen or x['output_sha256']==y['output_sha256']:continue
  if min(x['size'],y['size'])<6000 or max(x['size'],y['size'])>1048576:continue
  if not(x.get('md5_verified')and y.get('md5_verified')):continue
  seen.add(x['sha256'])
  yield x,y,manifest[x['md5_path']],cuts(x,4)
def experiment(task):
 x,y,manifest,po=task
 f=work(task)
 # Rebuild the earlier methods, separately, giving them no clean sector.
 donor=extract(y);d=plain(donor)
 baseline=[]
 with (root/x['image']).open('rb',buffering=0)as w:
  for c in po:
   b=physical(w,x['runs'],0,c);a=physical(w,x['runs'],c+512,x['size'])
   state=next(contexts(b,[c]))[1]
   left=fix(b,a,d,state)
   from suffix import candidates
   right=dict(candidates(b,a,d,state))
   part=physical(w,x['runs'],c,c+512)
   must(hd(b+part+a)==x['sha256'])
   baseline.append([c,int(part in left),int(part in right),int(part in donor),len((set(left)|set(right))-{part})])
 f.update(baseline=baseline,old=y['sha256'])
 return f
if __name__=='__main__':
 tasks=list(dataset());t=time.perf_counter()
 with concurrent.futures.ProcessPoolExecutor(5)as pool,open(sys.argv[1],'x',encoding='utf8')as w:
  for i,r in enumerate(pool.map(experiment,tasks)):
   print(json.dumps(r,ensure_ascii=False),file=w,flush=True)
   if not i%50:print(i,len(tasks))
 print('end',round(time.perf_counter()-t,2))