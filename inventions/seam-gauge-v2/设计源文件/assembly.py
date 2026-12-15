"""Create the working assembly. Threaded interfaces are shown as smooth reference envelopes."""
from pathlib import Path
from build123d import *
import os,itertools,json
from math import sqrt
base=Path(__file__).resolve().parents[1]
os.chdir(base/'打印件')
body=Rot(180,0,0)*import_step('01_body.step')
wheel=import_step('02_dial.step')
fork=import_step('03_fork.step')
def hex_stock(h):return extrude(RegularPolygon(10/sqrt(3),6),amount=h)
nut=Pos(0,0,-13.4)*(hex_stock(5.2)-Pos(0,0,-1)*Cylinder(3.03,8,align=(Align.CENTER,Align.CENTER,Align.MIN)))
screw=hex_stock(4)+Pos(0,0,-30)*Cylinder(3,30,align=(Align.CENTER,Align.CENTER,Align.MIN))
def units(g,reset):
 items=[body,nut,Pos(0,0,g)*wheel,Pos(0,0,g+2.4)*screw]
 if reset:items.append(Pos(0,12,0)*Rot(0,0,-90)*fork)
 return items
report=[]
for gap in [11.,10.,5.7,2.]:
 objs=units(gap,gap==11)
 vol=[]
 for a,b in itertools.combinations(objs,2):
  hit=a&b
  vol.append(0 if hit is None else abs(hit.volume))
 assert max(vol)<1e-6,(gap,vol)
 report.append({'盘下间隙':gap,'插复位叉':gap==11,'最大干涉mm3':max(vol),'标称探点相对脚底z':round(gap+2.4-30+22,3)})
# 复位叉不应遮蔽 x=18.5 至 24 的读数缺口。
sight=Pos(21.25,0,5.5)*Box(5,1.4,11)
overlap=units(11.,True)[-1]&sight
assert overlap is None or overlap.volume<1e-6
def pack(g,reset,name):
 objs=units(g,reset)
 for p,key,c in zip(objs,['Bridge','Nut M6','Graduated wheel','M6x30 envelope','Reset spacer'],['steelblue','silver','orange','silver','seagreen']):
  p.label=key;p.color=Color(c)
 a=Compound(children=objs);a.label=name
 os.chdir(base/'设计源文件')
 export_step(a,name+'.step')
 a2=import_step(name+'.step')
 assert a2.is_valid and len(a2.solids())==len(objs)
pack(5.7,False,'Assembly_measure')
pack(11.,True,'Assembly_reset')
(base/'试验记录'/'装配核验.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
print(report)