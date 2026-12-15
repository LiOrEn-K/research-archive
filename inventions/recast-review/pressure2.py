from recheck import *
sys.path.insert(0,str(R/'重审/简法'))
import replay
assert hd((R/'重审/简法/replay.py').read_bytes())=='6872f0b06697656dd6ae612ab43d6bf8b5496579ae51ba0cb12a9e6c7d902b0d'
def selected(tag):
 old={x['sha256']:(x,y,m)for x,y,m,po in tasks(tag)}
 for r in map(json.loads,(D/('D11.jsonl' if tag=='fresh'else 'J22.jsonl')).read_text('utf8').splitlines()):
  for z in r['items']:
   if z['f1'] and not(z['old_copy_oracle']or z['left']or z['right']or z['clean']):
    yield (*old[r['sha']],z['c'])
if __name__=='__main__':
 tag,dst=sys.argv[1:];xs=list(selected(tag));print(tag,len(xs))
 with concurrent.futures.ProcessPoolExecutor(6)as pool,open(dst,'x',encoding='utf8')as w:
  for idx,v in enumerate(pool.map(replay.trial,xs)):
   print(json.dumps(v,ensure_ascii=False),file=w,flush=True)
   print(idx,v['exact'],v['counts']['attempts'])