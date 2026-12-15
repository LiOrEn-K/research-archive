"""极值反例、独立零插值基准及强对照的逐件运算核验；不需联网。"""
from fold import *
import itertools,collections
def margins():
 # All five exterior points on an arm, with the inner neighbour already fixed.
 def arms(x):
  return [a for a in itertools.product((-1,0,1),repeat=5) if max(abs(u-v) for u,v in zip((x,)+a,a))<=1]
 for left,right,want in [(1,1,(7303,8101,8101)),(1,0,(7915,7958,8091))]:
  a=np.array([l[::-1]+(left,1,right)+r for l in arms(left)for r in arms(right)],np.int64)
  p=a[:,:12]@H[0];q=a[:,1:]@H[0,::-1]
  z=(int(max(abs(p).min(),abs(q).min())),int(((p+q).min()+1)//2),int(np.maximum(abs(p),abs(q)).min()))
  assert z==want,(z,want)
  print('合法补全、单相独立界、配对界、真最小双相峰：',len(a),*z)
def byqueue(x,w):
 # Independent implementation, zero stuffing then one 48-tap full convolution.
 h=np.stack([H[0],H[1],H[1,::-1],H[0,::-1]],axis=1).reshape(-1)
 q=np.zeros(4*len(x)-3,np.int64);q[::4]=x
 y=np.abs(np.convolve(q,h)); w=min(4*w,len(y))
 queue=collections.deque();out=[]
 for j,v in enumerate(y):
  while queue and queue[0]<=j-w:queue.popleft()
  while queue and y[queue[-1]]<v:queue.pop()
  queue.append(j)
  if j>=w-1:
   t=queue[0] if y[queue[0]] else -1
   if out and out[-1][2]==t:out[-1][0]=j-w+1
   else:out.append([j-w+1,int(y[queue[0]]),t])
 return np.array(out,np.int64)
def cost(s):return 12*s[0]+7*(s[8]+s[12])+6*s[10]
def check():
 f=loadflow()
 rng=np.random.default_rng(20261215);num=win=0
 for n in [1,2,4,12,63,128,129,777,4800,4811,9600]:
  for family in range(5):
   x=rng.integers(-32768,32768,n,dtype=np.int16)
   if family==1:x[:]=0
   if family==2:x[:]=np.resize(np.array([32767,-32768,0,1,-1]),n)
   if family==3:x[:]=0;x[max(0,n-6)]=-32768
   if family==4:x[:]=32767
   for w in [1,31,4800]:
    y=byqueue(x,w)
    assert np.array_equal(y,truth(x,w))
    for b in [17,128]:
     scores={}
     for m in [42,47,51,52,53,54]:
      z,s=rolling(f,x,m,w,b,1)
      assert np.array_equal(z,y),(n,b,m,w,family)
      scores[m]=s
     a=scores[42];c=scores[51]
     n1=c[0]-a[0];n2=c[12]-a[12];n0=c[9]-n1-n2
     assert min(n1,n2,n0)>=0 and 7*n0+n1==cost(a)-cost(c)
     assert c[8]<=scores[53][8] and (a[2:8]==c[2:8]).all()
     num+=1;win+=int(y[-1,0]+1)
 print('边界组数与窗起点合计：',num,win)
def records():
 rows=[json.loads(l)for l in (D/'终测.jsonl').read_text('utf8').splitlines()]
 files={v['name']for g in ['音频留出','节目留出','滑窗留出','交叉留出','终测留出']for v in read(D/(g+'.json'))}
 assert len(rows)==len(files)==24 and files=={r['name']for r in rows}
 for name,dig in read(D/'S4.json')['pins'].items():assert hashb((D/name).read_bytes())==dig,name
 for r in rows:
  z=r['modes']
  a=z['42']['counts'];c=z['51']['counts']
  n1=c[0]-a[0];n2=c[12]-a[12];n0=c[9]-n1-n2
  assert min(n1,n2,n0)>=0 and 7*n0+n1==cost(a)-cost(c)
  for k,v in z.items():
   assert len(v['ns'])==7 and statistics.median(v['ns'])==v['median']
   if 'tap_terms'in v:assert v['tap_terms']==cost(v['counts'])
 for k in ['42','47','51','52','53','54']:
  v=[r['modes'][k]for r in rows]
  print(k,sum(i['tap_terms']for i in v),sum(i['median']for i in v)/1e6,'ms')
if __name__=='__main__':
 if not __debug__:raise RuntimeError('请关闭 -O 优化')
 margins();check();records()