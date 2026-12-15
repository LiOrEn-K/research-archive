"""复核未调参的交付版；输入是叶脉/重审以及同级原始索引。禁止优化模式。"""
import sys,json,hashlib,time
from pathlib import Path
D=Path(__file__).resolve().parent
# 工作脚本从重审/发布执行，或从修订包中的 重审资料 执行
R=next(p for p in D.parents if (p/'取样/index.json').is_file()and(p/'再铸/程序/slope.py').is_file())
sys.path.insert(0,str(R/'再铸/程序'))
import pressure,fresh,slope,importlib.util
from bench import read,hd,cuts,extract,plain,concurrent,must
from multi import physical,verify_manifest
sys.path.insert(0,str(R/'再铸'))
import 家庭复验 as home
def tasks(tag):
 if tag=='fresh':
  yield from fresh.dataset();return
 assert tag=='jamfull'
 old={r['path']:r for r in read(R/'留出/index.json') if r['tag']=='focal'}
 seen=set();clear=set()
 for group in ['取样','留出','外检']:
  for x in read(R/group/'index.json'):seen.add(x['sha256']);clear.add(x['output_sha256'])
 for f in (R.parent/'回声桥四期/外部D').glob('*.inventory.json'):
  for x in read(f)['entries']:
   seen.add(x.get('sha256'));clear.add(x.get('output_sha256'))
 ms={x['path']:x for x in read(R/'重审/manifests.json')}
 for x in read(R/'重审/index.json'):
  y=old.get(x['path'])
  if not y or x['sha256']in seen or x['output_sha256']in clear or x['output_sha256']==y['output_sha256']:continue
  if min(x['size'],y['size'])<6000 or max(x['size'],y['size'])>1048576:continue
  if not(x.get('md5_verified')and y.get('md5_verified')):continue
  seen.add(x['sha256']);clear.add(x['output_sha256'])
  yield x,y,ms[x['md5_path']],cuts(x,4)
def audit(task):
 x,y,manifest,offsets=task
 raw=extract(y);d=plain(raw);rec=[]
 # Timed paths and search never see the target sector or the reference hash.
 with (R/x['image']).open('rb',buffering=0)as w:
  md=verify_manifest(w,x,manifest)
  for c in offsets:
   before=physical(w,x['runs'],0,c);after=physical(w,x['runs'],c+512,x['size'])
   start=time.perf_counter_ns()
   shots=list(home.search([before,after],raw))
   dt=time.perf_counter_ns()-start
   got,name,_=home.verify(shots,md)
   single=list(slope.run(before,after,d))
   # Access for scoring only.
   truth=physical(w,x['runs'],c,c+512);a=before+truth+after
   must(hd(a)==x['sha256']and hd(plain(a))==x['output_sha256'])
   must(got is None or got==a)
   ok={s for b,s,note in shots if b==a}
   f1=[v for b,s,v in shots if b==a and s=='单缺口切点反演']
   s1=[v for b,v in single if b==truth]
   must((got is not None)==bool(ok))
   rec.append(dict(c=c,old_copy_oracle=truth in raw,home=got is not None,left='左锚对照'in ok,right='后缀对照'in ok,
       f1=f1,fast=s1,raw_bad=len({b for b,s,note in shots if b!=a}),search_ns=dt,wrong_accept=bool(got and got!=a)))
 test=pressure.one(task)
 for r,(c,n,name,elapsed) in zip(rec,test['trials'],strict=True):
  assert c==r['c'];r.update(clean=name,trials=n)
 return dict(path=x['path'],sha=x['sha256'],plain=x['output_sha256'],donor=y['sha256'],runs=x['runs'],md5_file=x['md5_path'],items=rec)
if __name__=='__main__':
 tag,dst=sys.argv[1:3];jobs=list(tasks(tag))
 print(tag,len(jobs),flush=True);start=time.perf_counter()
 with concurrent.futures.ProcessPoolExecutor(6)as pool,open(dst,'x',encoding='utf8')as f:
  for i,r in enumerate(pool.map(audit,jobs)):
   print(json.dumps(r,ensure_ascii=False),file=f,flush=True)
   if not i%50:print(i,flush=True)
 print('elapsed',time.perf_counter()-start)