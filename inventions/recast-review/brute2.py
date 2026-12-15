from pressure2 import *
import brute
assert hd((R/'重审/简法/brute.py').read_bytes())=='0e35a4195d783b6512708d6bcfd9f85ed05da51d66ecbfd6179646a0d4d2b43e'
if __name__=='__main__':
 tag,dst=sys.argv[1:];xs=list(selected(tag));print(tag,len(xs),flush=True)
 with concurrent.futures.ProcessPoolExecutor(8)as pool,open(dst,'x',encoding='utf8')as w:
  for idx,v in enumerate(pool.map(brute.run,xs)):
   print(json.dumps(v,ensure_ascii=False),file=w,flush=True)
   print(idx,v['exact'],v['counts']['attempts'],flush=True)