"""共线跨缝桥 33/87. Unit mm; build123d 0.13.0. Run in a copy.
Coordinates are in USE orientation, z=0 the upper datum. Print rotated about X.
Meter envelope: INSIZE 1140-25, base 65 x 7, stem 1.6; verify your actual item.
https://www.insizeus.com/upfiles/file/Best%20seller%20brochure%20No.%20US27.pdf#page=33
"""
from pathlib import Path
from build123d import *
import os, json,sys,hashlib,math,itertools
from itertools import combinations
root=Path(__file__).resolve().parents[1]
out=root/'打印件';out.mkdir(exist_ok=True)
p,q=33.,87.
ds=[9.,21.,45.]
points=[(-p,0), (q,0),(-p,32)]
assert (q-ds[0])**2+(q-ds[1])**2==q*(p+q)
def b(dx,dy,dz,x,y,z):return Pos(x,y,z)*Box(dx,dy,dz)
def cyl(r,h,x,y,z):return Pos(x,y,z)*Cylinder(r,h)
# Ball sits on a 90-degree included cone, apex on the underside datum.
R=3.0
H=10+R*(1+math.sqrt(2))
def boss(x,y):
 outer=cyl(5.0,5,x,y,-12.5)
 bore=cyl(3.3,1.9,x,y,-14.25)
 taper=Pos(x,y,-11.8)*Cone(3.3,.3,3.0)
 return outer-bore-taper
def main(bore):
 plate=b(142,84,10,27,6,-5)
 for x,y in points:
  plate+=boss(x,y)
 for i,d in enumerate(ds):
  dep=6+i*2
  for y in [-36+dep/2,48-dep/2]:
   plate-=b(1.8,dep+.10,11,d,y,-5)
 for x in [-42,96]:plate-=b(4.1,1.8,11,x,0,-5)
 plate-=cyl(bore/2,11,0,0,-5)
 plate-=cyl(2.5,11,-18,10,-5)
 return plate
def frame():
 return b(14,71.6,2.4,0,0,1.2)-b(8,66,3,0,0,1.2)
def coupon():
 a=b(35,26,10,0,0,-5)+boss(0,-6)
 for x,dd in [(-8,2.8),(8,4.2)]:a-=cyl(dd/2,11,x,2,-5)
 return Rot(180,0,0)*(a-b(2.2,3,11,-16.5,0,-5))
def export(p,n,folder):
 assert p.is_valid and len(p.solids())==1
 assert abs(p.bounding_box().min.Z)<1e-5
 os.chdir(folder)
 export_step(p,n+'.step')
 assert export_stl(p,n+'.stl',tolerance=.012,angular_tolerance=.08)
 return {'mm':[round(x,4) for x in p.bounding_box().size],'cm3':round(p.volume/1000,5)}
def assembly():
 a=main(2.8);f=frame()
 base=b(7,65,20,0,0,10);pin=cyl(.8,H,0,0,-H/2)
 refs=[a,f,base,pin]+[Pos(x,y,-H+R)*Sphere(R) for x,y in points]
 for i,j in combinations(range(len(refs)),2):
  c=refs[i]&refs[j];assert c is None or abs(c.volume)<1e-5,(i,j)
 for m,name,col in zip(refs,['Bridge','Optional locator','Meter sole envelope','Probe envelope'],['teal','orange','silver','steelblue']):m.label=name;m.color=Color(col)
 for i,ball in enumerate(refs[4:]):ball.label='Ball'+str(i+1);ball.color=Color('silver')
 c=Compound(children=refs);c.label='Mounting reference only'
 os.chdir(root/'设计与核验')
 export_step(c,'assembly_view_only.step')
 return dict(reference_height_mm=H,intersections_mm3=0,contact_model='nominal, probe extended 17.24264 mm; only lower gauge envelope modelled')
if __name__=='__main__':
 data={}
 for tag,item in [('00_fit',coupon()),('01_bridge_28',Rot(180,0,0)*main(2.8)),('01_bridge_42',Rot(180,0,0)*main(4.2)),('02_frame_optional',frame())]:
  data[tag]=export(item,tag,out);print(tag,data[tag])
 data['assembly']=assembly()
 (root/'记录'/'建模核对.json').write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding='utf8')