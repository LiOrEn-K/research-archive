"""A portable single-hole run. The expected hash is checked AFTER the proposal."""
from pathlib import Path
import time, sys, json, hashlib, statistics
sys.dont_write_bytecode=True
R=Path(__file__).resolve().parent
sys.path.insert(0,str(R/'程序'))
from slope import run, contexts_for_cut, contexts, kernel, plain, must
def one():
 base=R/'样本'
 meta=next(x for x in json.loads((base/'cases.json').read_text('utf8'))if x['case']=='107B')
 damaged=(base/'107B.damaged.gz').read_bytes();old=(base/'107B.previous.gz').read_bytes()
 c=meta['offsets'][0];left=damaged[:c];right=damaged[c+512:];d=plain(old)
 t=time.perf_counter();vals=list(run(left,right,d));elapsed=time.perf_counter()-t
 sols=[(u,v)for u,v in vals if hashlib.md5(left+u+right).hexdigest()==meta['manifest']['md5']]
 must(len(sols)==1)
 patch,w=sols[0]
 must(hashlib.sha256(left+patch+right).hexdigest()==meta['original'])
 print('字节一致。缺失位置',c,'；缺失压缩字节 512；解压跨度',w['n'],'；旧版多出',w['remove'],'字节。')
 print('先找候选，再核对独立摘要。搜索耗时 %.2f ms。'%(elapsed*1000))
 state=next(contexts(left,[c]))[1]
 info=next(u for u in contexts_for_cut(left,right,d,state)if u[:2]==(w['q'],w['l'])and len(u[2])-u[3]==w['remove'])
 answers=[kernel(info,i)for i in range(3)]
 must(answers[0]==answers[1]==answers[2] and w['cut']in answers[0])
 print('以下只是相同边界条件下的切点计算，不计找边界、重编码和验真。')
 trials=[[],[],[]]
 for k in range(15):
  for i in ((k+j)%3 for j in range(3)):
   t=time.perf_counter_ns();z=kernel(info,i);trials[i].append(time.perf_counter_ns()-t)
   must(z==answers[0])
 for name,times in zip(['按切点逐一计算','每位置八个系数','每位置一个权重'],trials):
  print(name,'中位 %.2f 微秒'%(statistics.median(times)/1000))
 print('三法一致，候选切点（旧版局部字节坐标）：',answers[0])
if __name__=='__main__':one()