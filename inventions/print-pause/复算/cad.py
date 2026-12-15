"""Three independent M4 captive knobs; mm. +Z is the build axis."""
from pathlib import Path
import os,math,json,shutil,subprocess,hashlib,sys
from build123d import Box,Cylinder,Pos,extrude,Polygon,export_step,export_stl
import trimesh as tr, numpy as np
root=Path(__file__).resolve().parents[1]
def poly(x,y,n,d):
 return Polygon(*[(x+d/2/math.cos(math.pi/n)*math.cos((2*i+1)*math.pi/n),y+d/2/math.cos(math.pi/n)*math.sin((2*i+1)*math.pi/n)) for i in range(n)],align=None)
def seat(x,base,w,roof):
 return Pos(0,0,base)*extrude(poly(x,0,6,w),amount=roof-base)
def knob(f):
 # Octagon 22 across flats, 9.2 high; blind M4 pocket. All bodies have the same exterior.
 return extrude(poly(0,0,8,22),amount=9.2)-Pos(0,0,(f-1)/2)*Cylinder(2.4,f+1.2)-seat(0,f,7.5,f+3.8)
def coupon():
 z=Pos(0,0,2.6)*Box(42,15,5.2)
 for x,w in [(-13,7.3),(0,7.5),(13,7.7)]:
  z=z-Pos(x,0,.6)*Cylinder(2.4,2.2)-seat(x,1.4,w,6)
 # left end chamfer marker, through
 return z-Pos(-21,7.5,2.6)*Cylinder(2.6,8)
def build():
 os.chdir(root/'模型');out={}
 for n,a in [('00_fit',coupon()),('01_press',Pos(0,0,2)*Cylinder(18,4)+Pos(0,0,5.4)*Cylinder(3.05,2.8))]+[(t,knob(f))for t,f in zip('ABC',[1.4,2.4,3.4])]+[('D',extrude(poly(0,0,8,22),amount=9.2))]:
  assert a.is_valid and len(a.solids())==1
  export_step(a,n+'.step');assert export_stl(a,n+'.stl',tolerance=.008,angular_tolerance=.024)
  m=tr.load_mesh(n+'.stl');assert m.is_volume and m.body_count==1 and abs(m.volume-a.volume)<.4 and abs(m.bounds[0,2])<1.e-6
  out[n]=[m.extents.round(4).tolist(),round(a.volume,4),hashlib.sha256(Path(n+'.stl').read_bytes()).hexdigest()]
 (root/'证据'/'cad.json').write_text(json.dumps(out,indent=2),encoding='utf8');print(out)
def cut(app,d):
 d=Path(d).resolve();d.mkdir(exist_ok=True,parents=True)
 for f in sorted((root/'模型').glob('*.stl')):
  shutil.copyfile(f,d/f.name)
  shutil.copyfile(root/'复算'/'params.ini',d/'p.ini')
  dest=d/(f.stem+'.txt')
  result=subprocess.run([str(app),'--datadir','profile','--load','p.ini','--center','90,90','--export-gcode','--output','out.gcode',f.name],cwd=d,capture_output=True)
  if result.returncode:raise ValueError(result.stdout[-500:],result.stderr[-500:])
  os.replace(d/'out.gcode',dest)
  print(f, dest.stat().st_size)
if __name__=='__main__':
 if len(sys.argv)==1:build()
 elif len(sys.argv)==3:cut(*sys.argv[1:])
 else:raise SystemExit('cad.py [slicer-console-path workdir]')