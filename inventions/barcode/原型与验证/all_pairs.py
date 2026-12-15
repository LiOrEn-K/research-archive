"""每一对实心码体范围内的不同坏列 × 同一批1000个连续编号。只计几何，不代替解码。"""
import verify as v
import numpy as np
import json,csv
from pathlib import Path
def execute():
 u,m=np.triu_indices(334,1);u+=25;m+=25
 T=np.zeros((len(u),4),dtype=np.int32)
 for k in range(1000):
  txt=f'AB12345{k:03d}CD'
  ws=sorted(v.enum(txt),key=lambda w:w!=v.bbase(txt));assert len(ws)==22 and ws[0]==v.bbase(txt)
  # 每个位置打一个22位的可用码流集合。两列作交集即完整配对。
  a=np.frombuffer(''.join(v.row(w) for w in ws).encode('ascii'),dtype=np.uint8).reshape(22,384)
  f=(a==48).T.astype(np.uint32)@(np.uint32(1)<<np.arange(22,dtype=np.uint32))
  ok=f[u]&f[m];B=(ok&1)!=0;Y=ok!=0
  # 五种刚性偏移，独立于换码；不把二者串联。
  g=np.zeros(384,dtype=np.uint8)
  for d in range(-2,3):g|=np.roll(a[0]==48,d).astype(np.uint8)<<(d+2)
  S=(g[u]&g[m])!=0
  T[:,0]+=B;T[:,1]+=Y;T[:,2]+=S;T[:,3]+=Y&~S
 nr=len(u)*1000;A,Y,S,ONLY=map(int,T.sum(axis=0))
 assert (T[:,1]>=T[:,0]).all() and (T[:,2]>=T[:,0]).all()
 assert T[(u==101)&(m==315)][0].tolist()==[0,925,535,445]
 delta=T[:,1]-T[:,0]
 summary=dict(编号='AB12345000CD 至 AB12345999CD',取值='25..358 中取两个不同列，不计顺序，r=0；只计几何',列对=len(u),总组合=nr,原码=A,等宽=Y,平移=S,仅等宽=ONLY,原码冲突中新增比例=(Y-A)/(nr-A),完全无新增=int((delta==0).sum()),至少救回一张=int((delta>0).sum()),千张全可输出列对=int((T[:,1]==1000).sum()),千张全拒列对=int((T[:,1]==0).sum()),新增张数分位数=np.percentile(delta,[0,25,50,75,100]).tolist(),numpy=np.__version__)
 with (v.dst/'全列对.csv').open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.writer(f);w.writerow(['列1','列2','全B','等宽含原码','全B平移含原位','仅等宽可行']);w.writerows(np.column_stack([u,m,T]).tolist())
 (v.dst/'全列对.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps(summary,ensure_ascii=False))
if __name__=='__main__':execute()