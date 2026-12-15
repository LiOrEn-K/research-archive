"""跨缝桥V3.1。几何坐标法生成输入，与闭式估计分开。单位mm，以下均为仿真。"""
from pathlib import Path
import numpy as np,json,csv,math
out=Path(__file__).resolve().parents[1]/'记录'
seed=316248;n=50000;rg=np.random.default_rng(seed)
def u(v,m=1):return rg.uniform(-v,v,(n,m))
H=10+3*(1+2**.5)
# A: twin-ball end on the left; B: twin-ball end on the right.
loc=np.array([9.,21.,53.,-11.,-44.,45.])[None,:]
h=u(1.2);mx=u(.005,2);kx=u(.00010,2);my=u(.002,2);ky=u(.00015,2);tw=u(.00003,2)
def surface(x,y):
 idx=(x>=0).astype(int)
 def sel(arr):return np.where(idx,arr[:,1:2],arr[:,0:1])
 return idx*h+sel(mx)*x+sel(kx)*x*x/2+sel(my)*y+sel(ky)*y*y/2+sel(tw)*x*y
j_x=u(.18,3);j_y=u(.15,3);j_z=u(.045,3);j_slot=u(.18,6);jx=u(.18);jy=u(.18);base=H+u(.22)
def generate(s,noise):
 X=np.array([[-33.,87.,-33.]])+noise*j_x;Y=np.array([[0.,0.,32.]])+noise*j_y
 # mounting error common to placements, with residual seat play
 tx=noise*(jx+u(.09,6));ty=noise*(jy+u(.09,6))
 mat=np.stack([np.ones_like(X),X,Y],axis=1)
 weights=np.linalg.solve(mat,np.stack([np.ones_like(tx),tx,ty],axis=1))
 seam=loc+noise*(j_slot+u(.4,6));yaw=noise*np.deg2rad(u(.3,6));dy=noise*u(.5,6)
 def world(a,b):return s*((a-seam)*np.cos(yaw)-b*np.sin(yaw)),dy+s*((a-seam)*np.sin(yaw)+b*np.cos(yaw))
 r=0
 for i in range(3):
  x,y=world(X[:,i:i+1],Y[:,i:i+1])
  expected=np.sign(s*(np.array([-33.,87.,-33.])[i]-loc))
  assert np.all(x*expected>5)
  r+=weights[:,i,:]*(surface(x,y)+noise*(j_z[:,i:i+1]+u(.009,6)))
 x,y=world(tx,ty);assert np.all(x*np.sign(-s*loc)>5)
 return base+r-surface(x,y)+noise*u(.018,6)
def estimates(A,B):
 diff=A-B
 a,b,c=diff[:,0],diff[:,1],diff[:,2];d,e=-diff[:,3],-diff[:,4]
 g=(13*a-5*c+8*d)/16
 j=(d-e)/1.45-(5/28)*(a-c)
 f=g-j;ang=(a+b)/2-.55*g-.45*f
 s=(A+B)/2
 v=np.stack([b-(50*a+27*c)/77,s[:,1]-(8*s[:,0]+3*s[:,2])/11,s[:,3]-(6*s[:,0]+5*s[:,2])/11,s[:,4]-(39*s[:,2]-17*s[:,0])/22,ang,f],axis=1)
 return j,g,(a+b)/1.1,v
a0,b0=generate(1,0),generate(-1,0)
j0,g0,v0,res0=estimates(a0,b0)
assert max(np.max(abs(x-h[:,0])) for x in (j0,g0,v0))<1e-8 and np.max(abs(res0))<1e-8
A=np.round(generate(1,1),2);B=np.round(generate(-1,1),2)
fl=np.round(base+.725*j_z[:,0:1]+.275*j_z[:,1:2]+u(.015,4),2)
def stats(v):
 err=abs(v-h[:,0]);return [float(x) for x in [err.mean(),np.quantile(err,.95),err.max()]]
Ap=np.round(generate(1,1),2);Bp=np.round(generate(-1,1),2)
def evaluate(A,B,Ap,Bp):
 A=A.copy();B=B.copy()
 repeat=np.maximum(abs(A[:,3:5]-Ap[:,3:5]),abs(B[:,3:5]-Bp[:,3:5])).max(1)
 travel=np.c_[A[:,:5],Ap[:,3:5],B[:,:5],Bp[:,3:5]]
 A[:,3:5]=(A[:,3:5]+Ap[:,3:5])/2;B[:,3:5]=(B[:,3:5]+Bp[:,3:5])/2
 j,g,v3,rr=estimates(A,B)
 band=np.array([.06,.04,.04,.06,.035,.05])
 good=(abs(rr)<=band+1e-11).all(axis=1)
 good&=(np.abs(fl[:,0]-fl[:,1])<=.04+1e-12)&(np.abs(fl[:,2]-fl[:,3])<=.04+1e-12)&(np.abs(fl[:,:2].sum(1)-fl[:,2:].sum(1))<=.08+1e-12)
 good&=(fl.min(1)>=16.8)&(fl.max(1)<=17.7)
 good&=(repeat<=.05+1e-12)
 good&=(abs(travel-fl.mean(1)[:,None])<=1.30+1e-12).all(1)
 show=good&(abs(j)>.15+1e-12)&(abs(j)<=1.2+1e-12)&(abs(g)>.15+1e-12)&(abs(g)<=1.2+1e-12)&(j*g>0)
 return dict(N=n,mae_p95_max=stats(j),v3_same_base_mae_p95_max=stats(v3),four_slot_mae_p95_max=stats(g),passed=int(good.sum()),reported=int(show.sum()),wrong_sign=int((show&(j*h[:,0]<0)).sum()),reported_error_gt_020=int((show&(abs(j-h[:,0])>.20)).sum())),(j,g,v3,rr,good,show)
base_stats,(j,g,v3,rr,good,show)=evaluate(A,B,Ap,Bp)
assert good.mean()>=.9 and np.quantile(abs(j-h[:,0]),.95)<=.15
side=np.array([[1.,1.,1.,-1.,-1.,1.]])
tests={}
for name,offa,offb in [('朝向差0.12',.06,-.06),('板侧差0.12',side*.06,-side*.06),('各档A向均抬0.10',.10,0),('仅A的N档抬0.10',np.array([[0,0,0,.1,0,0]]),0),('同板参考处单点多0.15',np.array([[0,0,0,0,.15,0]]),0),('仅当跨缝才有板侧差0.12',np.array([[.06,.06,.06,-.06,0,.06]]),np.array([[-.06,-.06,-.06,.06,0,-.06]]))]:
 persistent=not(name.startswith('仅A') or name.startswith('同板'))
 tests[name]=evaluate(A+offa,B+offb,Ap+offa if persistent else Ap,Bp+offb if persistent else Bp)[0]
for index,a0,name in [(3,.10,'同处N两次均抬0.10'),(4,.15,'同处E两次均抬0.15')]:
 off=np.zeros((1,6));off[:,index]=a0
 tests[name]=evaluate(A+off,B,Ap+off,Bp)[0]
# smooth but non-quadratic: add z=0.25*(x/131)^3 to right panel only
def cubic(s):
 x=(np.array([-33,87,0])[:,None]-loc)*s
 zz=np.maximum(x/131,0)**3*.25
 return .725*zz[0]+.275*zz[1]-zz[2]
ca=cubic(1);cb=cubic(-1)
tests['右板三次项至131mm升0.25']=evaluate(*[np.round(v+c,2) for v,c in [(A,ca),(B,cb),(Ap,ca),(Bp,cb)]])[0]

# Real impossibility: all readings in contact move as if the two surfaces have a real step.
# Flat lands sampled away from the seam do not determine a local defect at x=0.
def bend(tipR,s):
 # Solve a rigid plane through 6 mm ball centres tangent to zRight=-.1+.0008*y^2.
 # Transverse-only bend permits exact side assignment at every station.
 orient=s
 X=np.array([-33.,87.,-33.]);Y=np.array([0.,0.,32.])
 ref=np.column_stack([np.ones(3),X,Y])
 readings=[]
 for d in loc[0]:
  sides=(orient*(X-d)>0).astype(float)
  probe=float(orient*(-d)>0)
  a=np.zeros(3)
  for _ in range(18):
   t1,t2=a[1:];nrm=np.array([-t1,-t2,1.]);nrm/=np.linalg.norm(nrm)
   ex=np.array([1.,0,t1]);ex/=np.linalg.norm(ex);ey=np.cross(nrm,ex)
   cent=X[:,None]*ex+Y[:,None]*ey+np.array([0,0,a[0]])
   ys=cent[:,1]
   for z in range(11):
    m=2*.0008*ys*sides;ys=cent[:,1]+3*m/np.sqrt(1+m*m)
   target=sides*(-.10+.0008*ys**2)+3/np.sqrt(1+(2*.0008*ys*sides)**2)
   a+=np.linalg.solve(ref,target-cent[:,2])
  assert max(abs(target-cent[:,2]))<1.e-9
  top=np.array([0,0,a[0]])+nrm*(H-3)
  angle=np.linspace(0,2*np.pi,721)
  face=top+tipR*(np.cos(angle)[:,None]*ex+np.sin(angle)[:,None]*ey)
  reach=np.full(len(angle),H)
  for _ in range(10):reach=(face[:,2]-probe*(-.10+.0008*(face[:,1]-reach*nrm[1])**2))/nrm[2]
  readings.append(float(reach.min()))
 return np.array(readings)[None,:]
finite=[]
for tip in (0.,.8,1.205):
 la,lb=bend(tip,1),bend(tip,-1);L=np.round(la,2);R=np.round(lb,2);v4,v4b,old,r=estimates(L,R)
 finite.append(dict(probe_r=tip,A=L.tolist()[0][:5],B=R.tolist()[0][:5],estimate=float(v4[0]),V3=float(old[0]),residuals=r.tolist()[0]))
 assert v4[0]<0
# Same 14 workpiece reads: V3 repeats 9 and 21 three times per orientation and 45 once.
# Compare errors on ALL rows, without selecting by its different software gates.
Ax=np.round(generate(1,1),2);Bx=np.round(generate(-1,1),2)
equalv3=((A+Ap+Ax-B-Bp-Bx)[:,:2]).sum(1)/3/1.1
summary=dict(equal14_v3_MAE_P95_max=stats(equalv3),note='纯数字试验。误差三项依次为全样本 MAE、P95、最大绝对误差，单位 mm；reported 为通过并且在方向判读区间内的组数。',seed=seed,ideal_max=float(np.max(abs(j0-h[:,0]))),basic=base_stats,tests=tests,bend=finite)
(out/'仿真摘要.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf8')
with (out/'五万组仿真.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f);w.writerow(['真值','前A','前B','A9','A21','A53','AN','AE','AN2','AE2','B9','B21','B53','BN','BE','BN2','BE2','后A','后B','hE','h4','V3','rD','r21','rN','rE','c','f','pass','show'])
 for i in range(n):
  w.writerow([round(h[i,0],8)]+[f'{t:.2f}' for t in [*fl[i,:2],*A[i,:5],*Ap[i,3:5],*B[i,:5],*Bp[i,3:5],*fl[i,2:]]]+[round(float(x),9) for x in [j[i],g[i],v3[i],*rr[i]]]+[int(good[i]),int(show[i])])
print('basic',base_stats)
for k,item in tests.items():print(k,item['passed'],item['reported_error_gt_020'],round(item['mae_p95_max'][1],5))
for v in finite:print('bend',v['probe_r'],v['estimate'],v['V3'],np.round(v['residuals'],5))