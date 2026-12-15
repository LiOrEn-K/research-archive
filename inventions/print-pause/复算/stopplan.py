"""Rendezvous M1: only isolated, vertical, constant-envelope bodies. Units: layers of 0.2 mm.
Inputs: order of A,B,C and optional blank D; spacing in mm. No printer commands.
An edge p->q requires p strictly before q. Insertions in one stop have no layers between them.
"""
from itertools import permutations
import heapq,json
from pathlib import Path
U=dict(A=26,B=31,C=36)
Z=46
class Blocked(ValueError):pass
def pack(row='ABC',gap=4,low=4,shoulder=7):
 if not isinstance(row,str) or not row or len(set(row))!=len(row) or not set(row)<=set('ABCD'):raise Blocked('distinct A B C D only')
 if not all(type(x)is int for x in(gap,low,shoulder)) or not 3<=gap<=48 or low not in range(0,9) or shoulder not in range(0,21):raise Blocked('invalid profile')
 xs={a:90+(22+gap)*(i-(len(row)-1)/2) for i,a in enumerate(row)}
 if min(xs.values())<16 or max(xs.values())>164:raise Blocked('bed')
 # Conservative exclusion functions after margins; adjacent swept prisms, no diagonal credit.
 def gapij(i,j):return abs(xs[i]-xs[j])-22
 H={(i,j):low if gapij(i,j)<=7 else 8 if gapij(i,j)<=18 else 48 for i in row for j in row if i!=j}
 T={(i,j):U[i]+shoulder if gapij(i,j)<=7 else 46 for i in row if i in U for j in row if i!=j}
 return xs,H,T
def solve(row='ABC',gap=4,low=4,shoulder=7):
 xs,H,T=pack(row,gap,low,shoulder)
 kinds=[a for a in row if a in U]
 V=[(a,k) for a in row for k in range(1,Z+1)]+[(a,0)for a in kinds]
 edge={x:{}for x in V};deg=dict.fromkeys(V,0)
 def link(a,b,c):
  if b not in edge[a]:deg[b]+=1
  edge[a][b]=c
 for a in row:
  for k in range(1,Z):link((a,k),(a,k+1),'local')
  if a in U:
   link((a,U[a]),(a,0),'seat');link((a,0),(a,U[a]+1),'roof')
 # Before j prints above k+head clearance, i must have already done layer k.
 for (i,j),h in H.items():
  for k in range(1,Z-h):link((i,k),(j,k+h+1),'head')
 for (i,j),h in T.items():
  if h<Z:link((i,0),(j,h+1),'tool')
 pending=[x for x in V if not deg[x]];heapq.heapify(pending)
 count=dict.fromkeys(V,0);back={};seq=[]
 while pending:
  x=heapq.heappop(pending);seq.append(x)
  count[x]+=int(x[1]==0)
  for y in edge[x]:
   if y not in back or count[x]>count[y]:count[y]=count[x];back[y]=x
   deg[y]-=1
   if deg[y]==0:heapq.heappush(pending,y)
 if len(seq)!=len(V):raise Blocked('cycle')
 events=[x for x in V if not x[1]]
 stops=max(count.values(),default=0)
 # Put each print action as late as needed, before the next dependent insertion.
 phase={x:(count[x]-1 if not x[1] else stops) for x in V}
 for x in reversed(seq):
  if x[1]:phase[x]=min([stops]+[phase[y] for y in edge[x]])
 assert all(phase[y]>=phase[x]+(not x[1])for x in V for y in edge[x])
 # layer-to-layer edges always rise in Z. Preserve local order.
 idx=lambda x:(phase[x],x[1] or 100,row.index(x[0]) if x[1]%2 else -row.index(x[0]))
 order=sorted(V,key=idx);loc={x:i for i,x in enumerate(order)}
 assert all(loc[x]<loc[y] for x in V for y in edge[x])
 state=dict.fromkeys(row,0);inst=set();plan=[];bounds=[];pauses=[]
 for x in order:
  a,k=x;t=phase[x]
  if k:
   assert k==state[a]+1 and all(j==a or state[j]<=k+H[a,j] for j in row)
   assert a not in U or k<=U[a] or a in inst
   state[a]=k;plan.append([a,k])
  else:
   assert state[a]==U[a] and all(j==a or state[j]<=T[a,j]for j in row)
   if len(pauses)==t:
    rec={'stop':t+1,'insert':'','heights':state.copy()};pauses.append(rec);plan.append(['!',t+1])
   pauses[t]['insert']+=a;inst.add(a)
 assert len(pauses)==stops and all(q==Z for q in state.values())
 if events:
  z=max(events,key=count.get);trace=[z]
  while z in back:z=back[z];trace.append(z)
  trace=trace[::-1];trace=trace[next(i for i,x in enumerate(trace)if not x[1]):]
  bounds=[[a+str(k or '*'),b+str(l or '*'),edge[a,k][b,l]] for (a,k),(b,l) in zip(trace,trace[1:])]
 return dict(row=row,gap=gap,low=low,shoulder=shoulder,centers=xs,stops=stops,pauses=pauses,chain=bounds,plan=plan,edges=sum(map(len,edge.values())))
def rank(row,gap=4,low=4,shoulder=7):
 valid=[]
 for perm in permutations(row):
  try:d=solve(''.join(perm),gap,low,shoulder)
  except Blocked:continue
  valid.append((d['stops'],sum(a!=b for a,b in zip(row,perm)),d['row']))
 return sorted(valid)
if __name__=='__main__':
 for r,g,h,t in [('ABC',4,4,7),('ACB',4,4,7),('ADC',4,3,7),('ABC',4,4,4),('ABC',8,4,7),('ABC',4,2,7)]:
  v=solve(r,g,h,t);print(r,g,h,t,v['pauses'],v['chain'])
