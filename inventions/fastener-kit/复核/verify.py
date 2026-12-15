"""Q3.1: kinematic screening only. No claim about real compliance, friction or errors.
Run with Python 3.10+ (stdlib). Run in a COPY: replaces the blank CSV forms.
"""
from pathlib import Path
import csv,itertools,random,math,json,hashlib
D=Path(__file__).resolve().parents[1];R=D/'记录'
K=(20,30,30,20)
def save(name,rows):
 with open(R/(name+'.csv'),'w',encoding='utf-8-sig',newline='')as f:csv.writer(f).writerows(rows)
def state(L,seat,H=0,err=0):
 if L==0:return '断'
 tip=seat+13-L+H+err
 if tip<10:return '锁'
 if tip<19:return '接'
 return '断'
def graph(codes,b,anchor,stroke):
 # Leftmost slide is driven; links consume up to b; grounded stations limit either slide.
 # No positive disturbance or inertial drive on disconnected components.
 adj=[set()for _ in range(5)];g=set()
 for i,k in enumerate(codes):
  if k!='断':adj[i].add(i+1);adj[i+1].add(i)
  if k=='锁':g.update((i,i+1))
 dist={0:0};queue=[0]
 while queue:
  j=queue.pop(0)
  for i in adj[j]:
   if i not in dist:dist[i]=dist[j]+1;queue.append(i)
 maxin=min([stroke]+[anchor+dist[j]*b for j in g if j in dist])
 return maxin,max(0,maxin-dist[4]*b)if 4 in dist else 0
def code(seq):return ''.join({0:'空',20:'短',30:'长'}[x] for x in seq)
q2=[];cases=list(itertools.product((0,20,30),repeat=4));n=0
# Nominal, plus explicit conditional sensitivity envelope (not measured tolerances)
b=1.25*(1+5.5/8.5)+.25;anchor=.625+1.2+.25+14*1.25/8.5
modes=[(.9,1.45,20,7.3),(b,anchor,19.6,8.8)]
for seq in cases:
 edges=[state(l,k)for l,k in zip(seq,K)]
 for j,p in enumerate(seq):
  for rise,err in itertools.product([0,2.2],[-.8,.8]):
   s=state(p,K[j],rise,err)
   assert s==edges[j];n+=1
 result=[]
 for gap,al,s,t in modes:
  xx,yy=graph(edges,gap,al,s)
  go=xx>=s-1e-7 and yy>t
  assert go==(seq==K),(seq,xx,yy)
  result.extend([round(xx,3),round(yy,3),'通' if go else '拒'])
 q2.append([code(seq),*seq,''.join(edges),*result])
save('理论81',[['顺序','位1','位2','位3','位4','级状态','名义输入上限','名义按最大空程估计输出','判定','敏感性输入上限','敏感性按最大空程估计输出','判定']]+q2)
assert sum(x[-1]=='通'for x in q2)==1
# Q1 false report: unconstrained output is moved separately by 9 mm after pre-check.
assert graph(['接','接','接','断'],.9,1.45,20)==(20,0)
def accept(x0,x4):return x0>=19.6 and x4>7.3
assert accept(20,9) and not accept(20,0)
assert state(30,20,7)=='接' # omitted cover, raised head escapes
assert 19.6-4*2.85<8.8   # excessive lost motion rejects a good test
def perimeter(s):return 30+2*math.hypot(15,7+s)+2*math.pi*(2.8+.5)
ring=[perimeter(i/10)for i in range(201)]
assert min(ring)==ring[0] and all(a<b for a,b in zip(ring,ring[1:]))
# ideal centre plane: at max travel left surface of band vs lid
assert (233-20-2.8-1)-208>1
summary=dict(tuples=len(q2),vertical_endpoint_checks=n,pass_per_mode=1,reject_per_mode=80,modes=modes,conditional_good_output_min=19.6-4*b,headroom=19.6-4*b-8.8,anchor_input_max=anchor+3*b,band_centerline_at_1mm=[ring[0],ring[-1]],unwanted_positive_example='independent left 9 mm',tilted_escape_mm=7)
(R/'行程.json').write_text(json.dumps(summary,indent=2),encoding='utf8')
rand=random.Random(1213)
A=[(h,L) for h in ['矮柄+薄盖','高柄+厚盖']for L in [0,20,30]]
rows=[]
for r in range(1,6):
 rand.shuffle(A)
 for cap,L in A:rows.append([r,cap,L]+['']*9)
save('A单站30',[['轮','配套','钉长0为空','起点满色','头底贴座或无钉','盖未翘','实测行程mm','窗色满或局部或底色','结果','有效性','异常或照片','耗时秒']]+rows)
rand.shuffle(cases)
save('B组合实测81',[['号','位1','位2','位3','位4','装钉贴座或空位','预检高位','行程mm','针落肩','最终高位','输出通拒或无效','用时秒','故障或图片']]+[[n,*p]+['']*8 for n,p in enumerate(cases,1)])
# 6 correct, 5 permutations, 4 missing, 4 one replacement, all short/long
f=list(sorted(set(itertools.permutations(K))-{K}))+[K]*6+[(20,)*4,(30,)*4]
for i,k in enumerate(K):
 for d in [0,50-k]:f.append(K[:i]+(d,)+K[i+1:])
assert len(f)==21 and f.count(K)==6
key=[];scores=[]
rand.shuffle(f)
pair=list(enumerate(f))
for batch in [1,2]:
 rand.shuffle(pair)
 for j,(idx,p) in enumerate(pair):
  sid='R%d-%02d'%(batch,1+j)
  first='B'if (idx+batch)%2 else '板'
  key.append([sid,*p,'通'if p==K else '拒',first])
  for method in [first,'板' if first=='B'else 'B']:
   scores.append([sid,method]+['']*7)
save('比较_备样者42',[['号','位1','位2','位3','位4','真值','先测']]+key)
save('比较_操作记录84',[['号','方法','通拒或无效','秒含回零','卡顿','真值后填','误放','误拒','备注']]+scores)
H=[['顺序','旧板各位头底间隙mm','新版各位头底间隙mm','旧板仅按全等高','新版按全在4至6','目标']]
def heights(p,ds):
 return [None if n==0 else round(max(0,n-d),3) for n,d in zip(p,ds)]
def passed(gaps):return all(g is not None and 4<=g<=6 for g in gaps)
old=[];new=[]
for seq in sorted(cases):
 a=heights(seq,(20.8,30.8,30.8,20.8));b=heights(seq,(15,25,25,15))
 yes=None not in a and len(set(a))==1
 if yes:old.append(seq)
 if passed(b):new.append(seq)
 assert passed(b)==(seq==K)
 H.append([code(seq),str(a),str(b),'通'if yes else '拒','通'if passed(b)else '拒','通'if seq==K else '拒'])
assert new==[K] and len(old)==4
save('孔板对比81',H)
n=0
for tol in (.2,.4,.5):
 tests=[(0,0,0)]+list(itertools.product([20,30],[-.4,.4],[-tol,tol]))
 for sample in itertools.product(tests,repeat=4):
  gaps=[max(0,L+d-k+5-z) if L else None for (L,d,z),k in zip(sample,K)]
  assert passed(gaps)==(tuple(p[0]for p in sample)==K)
  n+=1
assert n==19683
print('plate new and old',new,old,'endpoints inc. empties:',n)
print(summary)
