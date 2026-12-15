"""V3.1 reversible bridge. Dimensions in mm, use orientation (sole plane z=0); STL print pose inverted.
INSIZE 1140-25 reference 65x7 sole and 1.6 probe; check the real gauge, ties and joint before use.
The rigid schematic shows only the lower envelope and two idealized 2.5 x 1 mm strap paths, not heads.
https://www.insizeus.com/upfiles/file/Best%20seller%20brochure%20No.%20US27.pdf#page=33
"""
from pathlib import Path
from build123d import *
import numpy as np,json,math,os
from itertools import combinations
root=Path(__file__).resolve().parents[1]
out=root/'打印件'
def box(x,y,z,dx,dy,dz):return Pos(x,y,z)*Box(dx,dy,dz)
def cy(x,y,z,r,h):return Pos(x,y,z)*Cylinder(r,h)
R=3.; H=10+R*(1+math.sqrt(2)); balls=[(-33,0),(87,0),(-33,32)]
def seat(x,y):
 return cy(x,y,-12.5,5,5)-cy(x,y,-14.25,3.3,1.9)-Pos(x,y,-11.8)*Cone(3.3,.3,3.)
def openings(a):
 a-=cy(0,0,-5,2.1,12)
 for x in [-8.5,8.5]:
  for y in [-22,22]: a-=box(x,y,-5,3.8,4.8,11)
 return a
def bridge():
 a=box(27,6,-5,142,84,10)
 for x,y in balls:a+=seat(x,y)
 for d,dep in [(-11,8),(9,6),(21,8),(53,10)]:
  for y in [-36+dep/2,48-dep/2]:a-=box(d,y,-5,1.8,dep+.1,11)
 for x in [-42,96]:a-=box(x,0,-5,4.1,1.8,11)
 # large through hole marks the twin-foot end; small one is finger target
 a-=cy(-34,-20,-5,4.0,11)
 a-=cy(-18,10,-5,2.5,11)
 return openings(a)
def bench():
 # test the entire 65mm sole; three printed feet and one dry ball pocket.
 a=box(0,0,-5,44,76,10)
 for x,y in [(-17,-30),(-17,30),(17,0)]:a+=cy(x,y,-13.6,4,7.2)
 a+=seat(16,-28)
 return openings(a)
def strap(y):
 # open to the gauge and nominally bearing on its 20 mm upper surface
 return box(0,y,5,18,2.5,32)-box(0,y,5,16,3.5,30)
def assembly():
 base=box(0,0,10,7,65,20);stem=cy(0,0,-H/2,.8,H)
 parts=[bridge(),base,stem]+[Pos(x,y,3-H)*Sphere(3) for x,y in balls]+[strap(y) for y in [-22,22]]
 sizes=[]
 for i,j in combinations(range(len(parts)),2):
  hit=parts[i]&parts[j];vol=0. if hit is None else abs(hit.volume);sizes.append(vol)
  assert vol<1e-5,(i,j,vol)
 for m,label,col in zip(parts,['Bridge','Gauge sole','Stylus','Near ball','Far ball','Side ball','Tie 1','Tie 2'],['teal','slategray','darkorange','silver','silver','silver','orange','orange']):
  m.label=label;m.color=Color(col)
 os.chdir(root/'设计与核验')
 export_step(Compound(children=parts),'assembly_reference_only.step')
 return {'pairs':len(sizes),'max_interference_mm3':max(sizes),'standoff_mm':H,'ideal_tie_under_clearance_mm':H-11}
if __name__=='__main__':
 report={};out.mkdir(exist_ok=True);os.chdir(out)
 for n,shape in [('00_full_fit',bench()),('01_bridge',bridge())]:
  m=Rot(180,0,0)*shape
  assert m.is_valid and len(m.solids())==1 and abs(m.bounding_box().min.Z)<1e-7
  export_step(m,n+'.step');assert export_stl(m,n+'.stl',tolerance=.012,angular_tolerance=.08)
  report[n]={'bounds_mm':[round(v,5) for v in m.bounding_box().size],'solid_cm3':round(m.volume/1000,6)}
 report['assembly']=assembly()
 (root/'记录'/'CAD核对.json').write_text(json.dumps(report,indent=2),encoding='utf8');print(report)