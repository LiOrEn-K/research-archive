"""Q3.1 M6 kit checker, FDM PLA. All dimensions mm. ISO 4762 M6 envelope per
https://www.fasteners.eu/standards/iso/4762/ . Not a calibrated length gauge.
All other interfaces are custom and checked here, not covered by a labware standard.
"""
from pathlib import Path
from build123d import *
import math,os,sys,json,itertools,hashlib
import numpy as np,trimesh as tr
# Interface
shaft_mm=6.;head_mm=10.22;head_h_mm=6.
codes_mm=(20,30,30,20)
# Design
parts_dir='模型'
length_mm=208; rail_w_mm=40; mid_y_mm=0
holes_mm=(40,83,126,169); pin_x_mm=197.6; stroke_mm=20
tray_top_mm=19.6; floor_mm=10; deck_mm=22; cover_seat_mm=33.8
cover_top_mm=53.4; skin_mm=3.0; cover_ceiling_mm=(40.4,50.4)
slide_w_mm=18; race_mm=18.9; lower_h_mm=9; upper_h_mm=11
upper_d_mm=6.9;lower_d_mm=6.9; base_d_mm=8.0; relief_d_mm=7.9
guide_d_mm=6.8; guide_socket_mm=7.55; cross_cut_mm=9.6
posts_mm=[(16,-14.8),(16,14.8),(188,-14.8),(188,14.8)]
base_channels_mm=[(12,91),(98,177)]
top_channels_mm=[(10,50),(54,135),(140,202)]
cap_ranges_mm=[(11,49,14.8),(53,136,18.0),(140,178,14.8)]
tab_width_mm=11;tab_neck_mm=12
root=Path(__file__).resolve().parents[1]
def interfaces():return []
def slab(x0,x1,w,z0,z1,y=0):
 return Pos((x0+x1)/2,y,(z0+z1)/2)*Box(x1-x0,w,z1-z0)
def hole(x,y,d,z0,z1):
 return Pos(x,y,(z0+z1)/2)*Cylinder(d/2,z1-z0)
def tray():
 a=slab(0,length_mm,rail_w_mm,0,tray_top_mm)
 for l,r in base_channels_mm:a-=slab(l,r,race_mm,floor_mm,tray_top_mm+1)
 for x in holes_mm:a-=hole(x,0,base_d_mm,-1,floor_mm+1)
 for x,y in posts_mm:a+=hole(x,y,guide_d_mm,tray_top_mm-.1,38.2)
 return a
def frame():
 a=slab(0,length_mm,rail_w_mm,tray_top_mm,cover_seat_mm)
 for l,r in top_channels_mm:a-=slab(l,r,race_mm,deck_mm,35)
 a-=slab(-1,11,tab_neck_mm,deck_mm,35)
 for x in holes_mm:a-=slab(x-stroke_mm-5,x+5,cross_cut_mm,18,23)
 for x,y in posts_mm:a-=hole(x,y,guide_socket_mm,19,35)
 a-=slab(202,209,15.8,deck_mm,35)
 for s in (-1,1):
  a+=slab(207.9,246,10,19.6,33.8,15*s)
  a+=hole(240,15*s,5.6,33.7,44)
 return a
def lid():
 a=slab(0,length_mm,rail_w_mm,cover_seat_mm,cover_top_mm)
 for i,(l,r,w) in enumerate(cap_ranges_mm):a-=slab(l,r,w,32,cover_ceiling_mm[i==1])
 for x,y in posts_mm:a-=hole(x,y,guide_socket_mm,32,39.8)
 a-=hole(pin_x_mm,0,6.6,32,55)
 return a
def link(j):
 l,r=base_channels_mm[j]
 a=slab(l+stroke_mm,r,slide_w_mm,floor_mm,floor_mm+lower_h_mm)
 for x in holes_mm[2*j:2*j+2]:a-=hole(x,0,lower_d_mm,9,20)
 return a
def upper(j):
 l,r=top_channels_mm[j];a=slab(l+stroke_mm,r,slide_w_mm,deck_mm,deck_mm+upper_h_mm)
 if j==0:
  a+=slab(-10,31,tab_width_mm,22,33)+slab(-29,-9,slide_w_mm,22,33)
  a-=hole(-19,0,10,21,34)
 for i in [[0],[1,2],[3]][j]:
  x=holes_mm[i];h=13+codes_mm[i]
  if j==1:a+=hole(x,0,13.6,32.8,h)
  a-=hole(x,0,upper_d_mm,21,h+1)
  a-=Pos(x,0,h-.25)*Cone(upper_d_mm/2,relief_d_mm/2,.5)
 if j==2:
  for s in (-1,1):a+=slab(201.9,226,2.2,22,33,s*6.25)
  a+=slab(225,238,14.7,22,33)
  a+=hole(233,0,5.6,32.9,44)
 return a
def readpin():
 return hole(pin_x_mm,0,5.8,23.8,53.6)+hole(pin_x_mm,0,16,53.4,60.4)
def comb():
 a=slab(30,179,13,-5,0)
 for x in holes_mm:
  a+=hole(x,0,6.2,-.1,30.0)
  a+=Pos(x,0,31)*Cone(3.1,1.6,2.)
 return a
def build():return tray()
def control():
 a=slab(0,154,18,0,28)
 for x,h in zip(holes_mm,codes_mm):a-=hole(x-27.5,0,7.6,28-(h-5),29)
 return a
def bolt(i,L=0,dx=0,lift=0):
 x=holes_mm[i]-dx;z=13+codes_mm[i]+lift
 return hole(x,0,shaft_mm,z-(L or codes_mm[i]),z+.1)+hole(x,0,head_mm,z,z+head_h_mm)
def models():
 return dict(zip(['01_base','02_guide','03_lid','04_pull','05_link_L','06_bridge','07_link_R','08_flag','09_testpin','10_reset'],[tray(),frame(),lid(),upper(0),link(0),upper(1),link(1),upper(2),readpin(),comb()]))
def pose(name,a):
 p=Rot(180,0,0)*a if name[:2]in ('03','09')else a
 b=p.bounding_box();return Pos(-b.min.X,-b.min.Y,-b.min.Z)*p
def test_poses(parts):
 p=list(parts.values());cases={}
 def chk(n,V):
  boxes=[np.array([list(a.bounding_box().min),list(a.bounding_box().max)])for a in V];mx=0;num=0
  for i,j in itertools.combinations(range(len(V)),2):
   if np.min(np.minimum(boxes[i][1],boxes[j][1])-np.maximum(boxes[i][0],boxes[j][0]))<1e-6:continue
   v=V[i]&V[j];u=0 if v is None else abs(v.volume);mx=max(mx,u);num+=1
   assert u<1e-5,(n,i,j,u)
  cases[n]=[len(V),num,round(mx,7)]
 for dx in [0,5,10,15,20]:
  V=p[:3]+[Pos(-dx,0,0)*a for a in p[3:8]]+[bolt(i,dx=dx)for i in range(4)]
  if dx>=10:V+=[p[8]]
  chk('aligned_'+str(dx),V)
 chk('all_long',p[:8]+[bolt(i,30) for i in range(4)])
 chk('missing_4_home',p[:8]+[bolt(i)for i in range(3)])
 chk('zero',p[:8]+[p[9]])
 assert (p[8]&p[7]).volume>100 and (Pos(-6,0,0)*p[7]&p[8]).volume>5
 return cases
if __name__=='__main__':
 d=root/parts_dir;d.mkdir(exist_ok=True);os.chdir(d);parts=models();report={};parts['11_control']=control()
 for name,a in parts.items():
  b=pose(name,a);assert b.is_valid and len(b.solids())==1
  export_step(b,name+'.step');assert export_stl(b,name+'.stl',tolerance=.008,angular_tolerance=.04)
  m=tr.load_mesh(name+'.stl');assert m.is_volume and m.body_count==1 and abs(m.volume-b.volume)<.9 and abs(m.bounds[0,2])<1e-5
  report[name]=[m.extents.round(4).tolist(),round(a.volume/1000,4),hashlib.sha256(Path(name+'.stl').read_bytes()).hexdigest()]
  print(name,report[name][:2],flush=True)
 parts.pop('11_control')
 report['check']=test_poses(parts);os.chdir(root/'复核')
 p=list(parts.values())
 for s,name,col in zip(p,parts,['slategray','teal','gray','orange','navy','orange','navy','tomato','gold','violet']):s.label=name;s.color=Color(col)
 export_step(Compound(children=p[:8]+[bolt(i) for i in range(4)]+[Pos(0,0,9.2)*p[8]]),'assembly_only.step')
 (root/'记录'/'几何.json').write_text(json.dumps(report,indent=2),encoding='utf8')
 print(report['check'])