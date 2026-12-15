"""坐标法盲算：先生成接触点和深度读数，最后再和真值比较。全为定义的仿真，不含实物数据。"""
from pathlib import Path
import numpy as np,json,csv
dst=Path(__file__).resolve().parents[1]/'记录'
N=30000;seed=411205;rng=np.random.default_rng(seed)
def rand(a,k=1):return rng.uniform(-a,a,(N,k))
h=rand(1.2);J=np.arange(N)
coefs=[(0,rand(.005),rand(.0001),rand(.002),rand(.00015),rand(.00003)),(h,rand(.005),rand(.0001),rand(.002),rand(.00015),rand(.00003))]
def z(x,y,right):
 a,m,k,b,c,e=coefs[right];return a+m*x+k*x*x/2+b*y+c*y*y/2+e*x*y
H=10+3*(1+np.sqrt(2))
# CAD position uncertainty is common to one tool across all readings.
ux=np.array([[-33,87,-33]])+rand(.18,3);uy=np.array([[0,0,32]])+rand(.15,3)
uz=rand(.045,3);zero=H+rand(.22);slot=rand(.18,5);offset=rand(.18);offsetY=rand(.18)
slot[:,4]=slot[:,3] # repeat the same manufactured optimum slot
D=np.array([[9,21,45,87-np.sqrt(5220),87-np.sqrt(5220)]])
def get(side,noise):
 sg=1-2*side
 X=ux if noise else np.broadcast_to([[-33,87,-33]],(N,3))
 Y=uy if noise else np.broadcast_to([[0,0,32]],(N,3))
 # three vertical support weights from the plane through actual foot coordinates
 tx=offset+rand(.09,5) if noise else np.zeros((N,5))
 ty=offsetY+rand(.09,5) if noise else np.zeros((N,5))
 A=np.stack([np.ones_like(X),X,Y],axis=1)
 weights=np.linalg.solve(A,np.stack([np.ones_like(tx),tx,ty],axis=1))
 seam=D+(slot+rand(.4,5) if noise else 0);yaw=np.deg2rad(rand(.3,5)) if noise else np.zeros_like(tx)
 dy=rand(.5,5) if noise else np.zeros_like(ty)
 def world(a,b):
  return sg*((a-seam)*np.cos(yaw)-b*np.sin(yaw)),dy+sg*((a-seam)*np.sin(yaw)+b*np.cos(yaw))
 r=0
 for i in range(3):
  x,y=world(X[:,i:i+1],Y[:,i:i+1]);right=1-side if i==1 else side
  assert np.all(x*(2*right-1)>5)
  u=z(x,y,right)
  if noise:u+=uz[:,i:i+1]+rand(.009,5)
  r=r+weights[:,i,:]*u
 x,y=world(tx,ty);assert np.all(x*(2*side-1)>5)
 value=zero+r-z(x,y,side)
 return np.rint((value+rand(.018,5))*100).astype(int) if noise else value
def eps(v):return np.abs(v-h[:,0])
clean=get(0,False)-get(1,False)
err=eps((clean[:,0]+clean[:,1])*10/11)
assert err.max()<1e-8
L=get(0,True);R=get(1,True)
flat=zero+.725*uz[:,0:1]+.275*uz[:,1:2]
B=np.rint(100*(flat+rand(.015,4))).astype(int)
def stats(val):
 x=eps(val);return {'MAE':float(x.mean()),'P50':float(np.median(x)),'P95':float(np.quantile(x,.95)),'max':float(x.max())}
u=L-R;v=L+R
main=(u[:,0]+u[:,1])/110
E=(u[:,1]-.6*u[:,0]-.4*u[:,2])/55
T=(v[:,1]-(2*v[:,0]+v[:,2])/3)/200
read=np.column_stack([L[:,0],R[:,0],L[:,1],R[:,1],L[:,2],R[:,2]])
flatOK=(np.max(np.abs(B[:,[0,2]]-B[:,[1,3]]),axis=1)<=4)&(np.abs(B[:,:2].sum(axis=1)-B[:,2:].sum(axis=1))<=8)&(B.min(1)>=1500)&(B.max(1)<=1950)
ok=flatOK&(np.abs(E)<=.18+1e-12)&(np.abs(T)<=.055+1e-12)&(np.abs(main)<=1.40+1e-12)&(np.max(np.abs(read-B.mean(1)[:,None]),axis=1)<=120)
near=np.abs(main)<=.15
edge=ok&(np.abs(main)>1.2)
wrong=ok&(~near)&(~edge)&(main*h[:,0]<0)
summary={'备注':'仿真，非实物数据。mm。独立扰动按脚本中给出的均匀分布生成；支脚与触针为点，未含挠曲和温漂。','N':N,'seed':seed,'无噪最大绝对误差':float(err.max()),'两档全部样本':stats(main),'9单档':stats(u[:,0]/55),'等次数理论单档':stats((u[:,3]+u[:,4])/110),'通过输入与一致性':int(ok.sum()),'提示复测':int((~ok).sum()),'通过但不判方向':int((ok&near).sum()),'超出试验区间只记录':int(edge.sum()),'给出方向但与真值反向':int(wrong.sum())}
assert summary['两档全部样本']['P95']<=.15 and ok.mean()>=.9
# general counterexamples and a cross-bend check. Exact tangent plane to three R=3 spheres
# to quadratic transverse surfaces. Contact disk of the stylus has radius tipR.
def trial(h0,amp,sg,tipR):
 # global y is symmetric; local y positive toward offset anti-roll foot
 side=sg;curv=.0008*amp
 k=np.array([curv*side,curv*(1-side),curv*side])
 xy=np.array([[-33.,0],[87.,0],[-33.,32.]])
 M=np.column_stack([np.ones(3),xy])
 heights=h0*np.array([side,1-side,side]);ct=np.zeros(3)
 # 3D rigid frame with slopes caused by center heights; bottom point on each ball
 # changes with local gradient; for this transversely curved surface gradients are in y only.
 for _ in range(18):
  p,t=ct[1],ct[2];normal=np.array([-p,-t,1.]);normal/=np.linalg.norm(normal)
  ex=np.array([1.,0,p]);ex/=np.linalg.norm(ex);ey=np.cross(normal,ex)
  cent=xy[:,0:1]*ex+xy[:,1:2]*ey+np.array([0,0,ct[0]])
  yy=cent[:,1].copy()
  for j in range(9):
   slope=2*k*yy;yy=cent[:,1]+3*slope/np.sqrt(1+slope**2)
  target=heights+k*yy**2+3/np.sqrt(1+(2*k*yy)**2)
  ct+=np.linalg.solve(M,target-cent[:,2])
 assert max(abs(target-cent[:,2]))<1e-9
 base=np.array([0,0,ct[0]])+normal*(H-3)
 theta=np.linspace(0,2*np.pi,721)
 tip=base+tipR*(np.cos(theta)[:,None]*ex+np.sin(theta)[:,None]*ey)
 reach=np.full(len(theta),H)
 for _ in range(10):reach=(tip[:,2]-side*h0-side*curv*(tip[:,1]-reach*normal[1])**2)/normal[2]
 return reach.min()
summary['横向反例']=[]
for tipR in [0,.8,1.205]:
 l=trial(-.10,1,0,tipR);r=trial(-.10,1,1,tipR);hh=(l-r)/.55
 summary['横向反例'].append({'针端平面半径':tipR,'左':l,'右':r,'连续估计':hh,'0.01取格估计':(round(l*100)-round(r*100))/55})
 assert -.15<=hh<0
# Deliberate missing modes: common orientation error and a local unsampled depression at seam.
summary['无法排除的情况']='若左右有与方向绑定的相反偏置各0.06 mm，且只在工件上出现，差值可偏0.21818 mm。局部崩边、折线、支承区异物须另查。'
with (dst/'三万组仿真.csv').open('w',newline='',encoding='utf-8-sig') as f:
 w=csv.writer(f);w.writerow(['真值mm','前L','前R','L9','R9','L21','R21','L45','R45','后L','后R','估计mm','Rmm','Tmm','放行','近零','边界只记录']);w.writerows(([round(h[i,0],8)]+[f'{j/100:.2f}' for j in [*B[i,:2],*read[i],*B[i,2:]]]+[round(main[i],8),round(E[i],8),round(T[i],8),int(ok[i]),int(near[i]),int(edge[i])]) for i in range(N))
(dst/'仿真摘要.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(summary,ensure_ascii=False))