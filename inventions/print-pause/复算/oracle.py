"""Independent shortest-stop dynamic program. No dependency graph or planner functions used in the oracle.
Run in a fresh copy, without -O. States: printed count per body plus bit mask of inserted nuts.
"""
from pathlib import Path
from itertools import permutations
from collections import defaultdict
import json,csv,time
out=Path(__file__).resolve().parents[1]/'证据'
def oracle(row,gap,h,t):
 n=len(row);target=tuple(dict(A=26,B=31,C=36,D=-1)[a]for a in row)
 lens=range(n)
 near=[[j for j in lens if i!=j and abs(i-j)*(gap+22)<=29] for i in lens]
 dist=[[48 if i==j or abs(i-j)*(gap+22)>40 else 8 if abs(i-j)*(gap+22)>29 else h for j in lens] for i in lens]
 count=0;best=99
 states={((0,)*n,0):0}
 for z in range(n*46+1):
  nex={}
  for (s,done),cost in states.items():
   count+=1
   ready=0;step=[]
   for i in lens:
    if s[i]==target[i] and not (done>>i&1) and all(s[j]<=s[i]+t for j in near[i]):ready|=1<<i
    if s[i]<46 and all(s[j]<=s[i]+1+dist[i][j] for j in lens):
     step.append((0 if s[i]!=target[i] else 1<<i,s[:i]+(s[i]+1,)+s[i+1:]))
   sub=ready
   while True:
    mask=done|sub;nc=cost+int(bool(sub))
    for req,q in step:
     if req and not req&mask:continue
     key=q,mask
     if nc<nex.get(key,99):nex[key]=nc
    if z==n*46:best=min(best,nc)
    if sub==0:break
    sub=(sub-1)&ready
  states=nex
 return best,count
def validate(d):
 row=d['row'];g=d['gap'];h=d['low'];t=d['shoulder']
 s=dict.fromkeys(row,0);p=set();U=dict(A=26,B=31,C=36)
 for a,k in d['plan']:
  if a=='!':
   group=d['pauses'][k-1];assert s==group['heights'] and group['insert']
   for u in group['insert']:
    assert u not in p and s[u]==U[u]
    for v in row:
     if abs(row.index(u)-row.index(v))*(g+22)<=29:assert s[v]<=s[u]+t
    p.add(u)
  else:
   assert k==s[a]+1 and (k<=U.get(a,46) or a in p)
   for v in row:
    dx=abs(row.index(a)-row.index(v))*(g+22)
    if 0<dx<=40:assert s[v]-k<=(h if dx<=29 else 8)
   s[a]+=1
 assert min(s.values())==max(s.values())==46 and p==set(row)-{'D'}
if __name__=='__main__':
 from stopplan import solve,Blocked
 rows=[''.join(r) for r in permutations('ABC')]+['ADC','BDA','CDB']
 cases=[(r,4,h,t)for r in rows for h,t in [(4,7),(4,0),(4,4),(3,7),(2,7),(0,0)]]+[('ACB',8,4,7),('ABC',19,4,7),('ABC',48,4,7),('ACB',48,4,7),('A',4,4,7),('D',4,4,7),('AB',4,4,7),('AB',7,3,2)]
 table=[]
 for params in cases:
  m,n=oracle(*params);d=solve(*params);validate(d)
  assert m==d['stops'],(params,m,d['stops'])
  table.append([*params,m,d['stops'],n])
 with (out/'逐状态对照.csv').open('w',encoding='utf-8-sig',newline='')as f:
  w=csv.writer(f);w.writerow(['row','gap_mm','hotend_net_layers','tool_net_layers','oracle','graph','states']);w.writerows(table)
 for params in [('',4,4,7),('AA',4,4,7),('ABC',2,4,7),('ABCD',28,4,7),('ACD',4,9,7),('ABC',4,0,-1),('A',4.4,4,7),('AM',4,4,7),('ABC',49,4,7)]:
  try:solve(*params);raise AssertionError(params)
  except Blocked:pass
 print(len(table),'cases',sum(v[-1]for v in table),'state visits. 9 negative inputs rejected')