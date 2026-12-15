"""不需要原盘：复测各组所有单删命中点；--all 则包含未命中位置。"""
import sys,zipfile,json,time
from pathlib import Path
D=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(D.parents[1]/'再铸/程序'))
import slope
from bench import hd,must,plain
from statistics import median
from time import perf_counter_ns as clock
from itertools import permutations
import sys,numpy as np,ctypes as ct
if not __debug__:raise RuntimeError('Disable -O')
core=ct.CDLL(str(D/'fair.dll')).strong
core.argtypes=slope.core.argtypes
original=slope.kernel
def fair(data,mode):
 q,l,source,n,H,s,seed,crc=data;delta=len(source)-n
 must(s.flags.c_contiguous and s.dtype==np.int32 and 1<=delta<=1536)
 out=np.empty(n+1,np.int32)
 k=core(n,delta,source,len(s),s.ctypes.data,H,len(H),seed,crc,out.ctypes.data,mode)
 must(0<=k<=n+1)
 return out[:k].tolist()
def series(fn,modes,loops,expected):
 ns={str(j):[]for j in modes}
 for r in range(loops):
  for j in modes[r%len(modes):]+modes[:r%len(modes)]:
   t=clock();got=fn(j);elapsed=clock()-t
   must(got==expected);ns[str(j)].append(elapsed)
 return ns
def allsearch(before,after,d,mode):
 try:
  slope.kernel=lambda data,_:fair(data,mode)
  return list(slope.run(before,after,d))
 finally:slope.kernel=original
def run(tag,full):
 with zipfile.ZipFile(D/'试验材料.zip')as f:
  docs={r['sha']:r for r in json.loads(f.read('cases.json'))}
  speed=[];alltime=[];count=0
  for r in map(json.loads,(D/(tag+'.jsonl')).read_text('utf8').splitlines()):
   doc=docs[r['sha']]
   if not full and not any(t['fast']for t in r['items']):continue
   raw=f.read(doc['sha']);old=f.read(doc['old'])
   must(hd(raw)==r['sha']and hd(old)==r['donor'])
   d=plain(old)
   for z in r['items']:
    if not full and not z['fast']:continue
    c=z['c'];b=raw[:c];a=raw[c+512:];ctx=next(slope.contexts(b,[c]))[1]
    found=False
    for data in slope.contexts_for_cut(b,a,d,ctx):
     q,l,src,n,H,s,seed,crc=data;gap=len(src)-n
     ref=original(data,2)
     for j in range(4):must(fair(data,j)==ref)
     hit=any((q,l,gap,n)==(v['q'],v['l'],v['remove'],v['n'])and v['cut']in ref for v in z['fast'])
     found|=hit;count+=1
     ns=series(lambda j:fair(data,j),[0,1,2,3],12 if hit else 4,ref)
     if hit:speed.append(ns)
    must(found==bool(z['fast']))
    ref=list(slope.run(b,a,d))
    must(any(t==raw[c:c+512]for t,h in ref)==found)
    for j in (1,2,3):must(allsearch(b,a,d,j)==ref)
    alltime.append(series(lambda j:allsearch(b,a,d,j),[1,2,3],6 if found else 3,ref))
  show=lambda rr:[round(median(median(r[k]) for r in rr)/1000,2) for k in rr[0]]
  print(tag,'核对分支',count,'成功分支',len(speed),'内核微秒(0/1/2/3)',show(speed))
  print(tag,'位置数',len(alltime),'专用搜索微秒(1/2/3)',show(alltime))
if __name__=='__main__':
 for name in ('D11','J22'):run(name,'--all'in sys.argv)