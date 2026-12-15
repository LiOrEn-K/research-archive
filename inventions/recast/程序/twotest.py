from tandem import *
def targets():
 cases={}
 for r in map(json.loads,open(P.parent/'实测/sweep-deb10-deb12.jsonl',encoding='utf8')):
  idx=[z['c']for z in r['hits'] if z['unseen'] and z['exact'] and z['op'][0]==0 and 1<=z['delta']<=6]
  cases[r['sha']]=[(u,v) for u,v in itertools.combinations(sorted(set(idx)),2) if 1024<=v-u<=4608]
 ms={(x['tag'],x['path']):x for x in read(root/'取样/manifests.json')}
 for x,y in pairs('deb10-deb12'):
  for a,b in cases[x['sha256']]:yield x,y,ms[x['tag'],x['md5_path']],a,b
def work(arg):
 x,y,manifest,c,f=arg
 d=plain(extract(y))
 with (root/x['image']).open('rb',buffering=0)as w:
  md=verify_manifest(w,x,manifest)
  before=physical(w,x['runs'],0,c);mid=physical(w,x['runs'],c+512,f);after=physical(w,x['runs'],f+512,x['size'])
  stats=collections.Counter();hits=[];time0=time.perf_counter()
  bench=[]
  def verify(M,goal,H,s,b,k,e,expect):
   must(sorted(joint(M,goal,H,s,b,k,e,True)[0])==sorted(expect))
   bench.append((M,goal,H,s,b,k,e))
  results=list(dual(before,mid,after,d,stats,verify))
  secs=round(time.perf_counter()-time0,4)
  for (j,k),meta in results:
   patched=before+j+mid+k+after
   ok=hashlib.md5(patched).hexdigest()==md
   ref=physical(w,x['runs'],0,x['size'])
   must(hd(ref)==x['sha256'] and ok==(patched==ref))
   hits.append(dict(exact=ok,**meta))
  return dict(path=x['path'],sha=x['sha256'],cuts=[c,f],stats=stats,seconds=secs,hits=hits)
if __name__=='__main__':
 group=list(targets())
 with concurrent.futures.ProcessPoolExecutor(5)as pool,open(sys.argv[1],'x',encoding='utf8')as w:
  for r in pool.map(work,group):
   print(json.dumps(r,ensure_ascii=False),file=w,flush=True)
   print(r['path'][-26:],r['cuts'],r['stats']['joins'],len(r['hits']),r['seconds'],flush=True)