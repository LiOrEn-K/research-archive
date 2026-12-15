"""离线重跑：读取受控材料，屏蔽扇区后才调用原算法，比较是否联动后文。
不可使用 -O。无参数只跑原有综合对照以外的全部新增点；--all 重跑所有位置。
"""
from pathlib import Path
import concurrent.futures as cf,sys,zipfile,json,hashlib,zlib,collections,argparse
D=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(D.parents[1]/'再铸'))
import 家庭复验 as home
import slope,lens,numpy as np
from bench import hd,must,plain,contexts,cuts
def control(b,a,d):
 # Hold suffix copies fixed during screening only. Restore a live lookahead at re-encoding.
 ctx=next(contexts(b,[len(b)]))[1]
 if ctx is None:return
 p,H,h,m=ctx
 prefix=zlib.decompressobj(31).decompress(b,lens.MAX+1)
 if len(prefix)!=m:return
 seed=zlib.crc32(prefix);crc=int.from_bytes(a[-8:-4],'little')
 for l in lens.anchor(H,d):
  for q,n,r in slope.itertools.islice(lens.phases(a,ctx,d,l),48):
   w=lens.build(a,ctx,q,n,seed)
   if w is None:continue
   _,_,s,tail,var,_=w
   # Same suffix length, no variable suffix contribution in this matrix.
   sm=np.zeros(len(s),np.int32);M=np.zeros((n,8),np.uint32)
   must(lens.lib.fold(n,len(s),sm.ctypes.data,M.ctypes.data)==0)
   initial=zlib.crc32(bytes(n),seed)
   for which,x in [('L',d[l:l+n]),('R',d[r-n:r])]:
    if len(x)!=n:continue
    tail[var]=np.frombuffer(x,'u1')[s[var]+n]
    goal=crc^zlib.crc32(tail,initial)
    for part,desc in lens.search(M,goal,d[l:r]):
     must(zlib.crc32(tail,zlib.crc32(part,seed))==crc)
     live=tail[:320].copy();mask=var[:320];live[mask]=np.frombuffer(part,'u1')[s[:320][mask]+n]
     patch=lens.replay(b,a,ctx,part,live.tobytes(),q)
     if patch:yield b+patch+a,which,desc
def run(b,a,old,md):
 d=plain(old)
 proposals=list(home.search([b,a],old))
 found,name,note=home.verify(proposals,md)
 orig=[k for x,k,v in proposals if x==found]
 slow=[(b+t+a,'s',v) for t,v in slope.run(b,a,d)]
 single=home.verify(slow,md)[0]
 alt=list(control(b,a,d))
 base=home.verify(alt,md)[0]
 return found,single,base,orig,sorted({k for x,k,v in alt if x==base}),len({x for x,k,v in alt})
def read(name):
 return [json.loads(s)for s in (D/name).read_text('utf8').splitlines()]
def extra(t):return bool(t['f1'])and not(t['old_copy_oracle']or t['left']or t['right']or t['clean'])
def job(data):
 rec,row,full=data
 with zipfile.ZipFile(D/'试验材料.zip')as zipf:
  ref=zipf.read(rec['sha']);old=zipf.read(rec['old'])
 must(hd(ref)==row['sha']and hd(old)==row['donor']and rec['path']==row['path']and hd(plain(ref))==row['plain'])
 must(cuts(dict(path=rec['path'],size=len(ref)),4)==rec['cuts'])
 for_key=[]
 for t,c in zip(row['items'],rec['cuts'],strict=True):
  must(c==t['c'])
  if not(full or extra(t)):continue
  b=ref[:c];a=ref[c+512:]
  found,single,base,orig,which,num=run(b,a,old,rec['md5'])
  must(all(u is None or u==ref for u in (found,single,base)))
  must((found is not None)==t['home']and ('单缺口切点反演'in orig)==bool(t['f1'])and ('左锚对照'in orig)==t['left']and ('后缀对照'in orig)==t['right']and (single is not None)==bool(t['fast']))
  for_key.append(dict(c=c,home=found is not None,f1=bool(t['f1']),fast=single is not None,held=which,num_alt=num,extra=extra(t)))
 return dict(group=rec['group'],sha=rec['sha'],items=for_key)
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--all',action='store_true');ap.add_argument('--out',type=Path);ap.add_argument('--workers',type=int,default=4);args=ap.parse_args()
 with zipfile.ZipFile(D/'试验材料.zip')as f:cases=json.loads(f.read('cases.json'))
 rows=read('D11.jsonl')+read('J22.jsonl')
 jobs=[(r,t,args.all)for r,t in zip(cases,rows,strict=True) if args.all or any(extra(i) for i in t['items'])]
 out=args.out.open('x',encoding='utf8') if args.out else None
 try:
  counts=collections.defaultdict(collections.Counter)
  with cf.ProcessPoolExecutor(args.workers)as pool:
   for i,r in enumerate(pool.map(job,jobs)):
    if out:print(json.dumps(r),file=out,flush=True)
    if not (i+1)%50:print('完成文件',i+1,flush=True)
    for t in r['items']:
     counts[r['group']].update(dict(positions=1,home=int(t['home']),f1=int(t['f1']),single=int(t['fast']),fixed=int(bool(t['held'])),extra=int(t['extra']),extra_fixed=int(t['extra']and bool(t['held']))))
  for k,c in counts.items():print(k,dict(c),flush=True)
 finally:
  if out:out.close()
if __name__=='__main__':main()