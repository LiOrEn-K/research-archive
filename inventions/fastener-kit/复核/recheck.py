"""Q3.1 extra checks. Run only in a scratch copy, after plate.py + cut.py.
Uses real STEP parts and slicer E values; no test of physical friction or dimensions."""
import hashlib,itertools,os,re,json
from pathlib import Path
import numpy as np
from kit_model import *
D=Path(__file__).resolve().parents[1]
F=Path.cwd()/'工作/cut/paths/12.internal.txt'
rows={}
def intersection(x,y):
 q=x&y
 return 0 if q is None else abs(q.volume)
def get(f):return import_step(str(D/f))
control=get('模型/11_control.step')
gaps=[]
for x,h in zip((12.5,55.5,98.5,141.5),(15,25,25,15)):
 for L in (20,30):
  gap=max(0,L-h);z=28+gap
  pin=hole(x,9,6,z-L,z+.1)+hole(x,9,10,z,z+6)
  v=intersection(control,pin);w=intersection(control,Pos(0,0,-.1)*pin)
  assert v<1e-5 and w>1
  gaps.append([x,h,L,gap,round(w,5)])
rows['board_CONTACT'] = gaps
# The 7.6 mm holes of the OLD plate are narrower than the head.
# A lower pocket cannot sink a 9.78+ mm head to the floor of the deeper hole.
d=models()
comb1=d['10_reset']; comb0=slab(30,179,13,-5,0)
for x in holes_mm:
 comb0+=hole(x,0,5.6,-.1,26)
 comb0+=Pos(x,0,27)*Cone(2.8,1.6,2.)
C=list(d.values())[:8]
mis=[Pos(0,dy,0)*u for u,dy in zip(C,[0,.36,.36,.805,-.445,.805,-.445,.805])]
assert max(intersection(a,b)for a,b in itertools.combinations(mis,2))<1e-5
err=[]
for tool in (comb0,comb1):
 err.append([round(intersection(Pos(0,.18,0)*tool,t),5) for t in mis])
assert max(err[0])==0 and min(err[1][3:])>1
rows['comb_offset_1_25'] = err
# Domain check: other actual lengths can also bridge all four stages.
outside=[16,25,25,16]
for dx in [0,5,10,15,20]:
 solids=C[:3]+[Pos(-dx,0,0)*a for a in C[3:]]
 for i,L in enumerate(outside):
  p=bolt(i,L,dx)
  assert max(intersection(p,w) for w in solids)<1e-5
rows['out_of_scope_clear_poses']=5
# A: mate the short and high covers; compare reverse placement and no-load tilt.
for k,name in enumerate(('A_low_assembly.step','A_high_assembly.step')):
 shapes=get('试打与排版/'+name).solids()
 def one(z0,z1,size):
  match=[m for m in shapes if abs(m.bounding_box().min.Z-z0)<1e-4 and abs(m.bounding_box().max.Z-z1)<1e-4 and abs(m.bounding_box().size.X-size)<1e-4]
  assert len(match)==1;return match[0]
 base=one(0,38.2,80);cap=one(33.8,43.4+10*k,52)
 handle=one(22,33+10*k,79)
 assert intersection(base,cap)<1e-5
 rev=intersection(base,Pos(57,0,0)*Rot(0,0,180)*cap)
 assert rev>1
 tilt=[];lip=[];frame=one(19.6,33.8,98)
 for x in (12,15,18):
  t=Pos(0,0,22)*Rot(0,-4,0)*Pos(-x,0,-22)*handle
  lip.append(round(intersection(t,frame),5))
  t=Pos(-18,0,22)*Rot(0,-4,0)*Pos(18-x,0,-22)*handle
  tilt.append(round(intersection(t,cap),5))
 print(k,tilt,lip);assert min(tilt)>0 and min(lip)>0
 rows[name]=dict(reversed_overlap_mm3=round(rev,5),tilt4_about_new_edge_vs_lid=tilt,tilt4_about_old_edge_vs_lip=lip)
# XY position of the estimated deposited mass in each of the two A handles.
assert F.exists()
layout=json.loads((D/'记录/排版.json').read_text(encoding='utf8'))['A31_with_control']
assert layout['sha']==hashlib.sha256((D/'试打与排版/A31_with_control.stl').read_bytes()).hexdigest()
text=F.read_text(encoding='utf8')
rx=re.compile(r'([XYE])(-?[\d.]+)');x=y=0
seg=[]
for ln in text.splitlines():
 if ln.startswith('G1 '):
  p=dict(rx.findall(ln.split(';')[0]));a=float(p.get('X',x));b=float(p.get('Y',y));e=float(p.get('E',0.0))
  if e>0 and (x!=a or y!=b):seg.append([(x+a)/2,(y+b)/2,e])
  x,y=a,b
data=np.array(seg);data[:,:2]-=135-np.array(layout['xyz'][:2])/2
for i in (3,4):
 lo,hi=np.array(layout['boxes'][i])[:,:2]
 part=data[np.logical_and(data[:,:2]>lo-.1,data[:,:2]<hi+.1).all(axis=1)]
 cx=float(np.average(part[:,0]-lo[0]-29-20,weights=part[:,2]))
 assert -18<cx<0
 rows['slider_'+str(i)]=[len(part),round(cx,5),round(cx+18,5)]
(D/'记录/装配反例.json').write_text(json.dumps(rows,indent=2),encoding='utf8')
print(rows)