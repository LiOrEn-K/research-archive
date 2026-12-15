"""Read-only cross-check of the eight manufactured solids plus the three-part layout."""
from pathlib import Path
import numpy as np, trimesh as tr,manifold3d as md,json,hashlib
from build123d import import_step,Box,Pos,Rot
from itertools import combinations
from shapely import Polygon,Point,box
root=Path(__file__).resolve().parent.parent;part=root/'打印件';v=root/'试验记录'
def mesh(p):
 a=tr.load_mesh(p)
 assert a.is_volume and a.is_watertight and a.is_winding_consistent
 assert min(a.bounds[:,2])==0 and max(a.extents)<160.001
 return a
def manifold(a):
 obj=md.Manifold(md.Mesh(vert_properties=np.array(a.vertices,dtype=np.float32),tri_verts=np.array(a.faces,dtype=np.uint32)));assert obj.status()==md.Error.NoError;return obj
def rot(a):return a.rotate([180,0,0])
def vol(a,b):return (a^b).volume()
def cross(obj,z):return obj.slice(z).to_polygons()
def findhex(a,z,x=0):
 ps=[np.array(p) for p in cross(a,z)]
 cand=[p for p in ps if abs((p[:,0].min()+p[:,0].max())/2-x)<.02 and 9 < np.ptp(p[:,1]) <12]
 assert len(cand)==1
 return float(np.ptp(cand[0][:,1]))
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
report={};shapes={};layers=0;maxnew=0.
# Only the two delivery directories contain production parts with manifests.
# bridge_model.py writes separate development exports under 设计源文件/generated.
paths=sorted([*part.glob('*.stl'),*(root/'备用孔径').rglob('*.stl')])
assert len(paths)==9
for path in paths:
 a=mesh(path)
 if 'three_parts' in path.name:
  pack=a;continue
 manifest=json.loads(path.with_suffix('.manifest.json').read_text(encoding='utf8'))
 assert sha(root/'设计源文件/bridge_model.py')==manifest['source']['sha256']
 obj=manifold(a);m=import_step(str(path.with_suffix('.step')))
 assert a.body_count==1 and len(m.solids())==1 and m.is_valid and abs(m.volume-a.volume)/m.volume < .001
 assert (abs(np.array(list(m.bounding_box().size))-a.extents)<.002).all()
 h=round(a.extents[2]/.2);layers+=h
 seq=[obj.slice((k+.5)*.2) for k in range(h)]
 assert all(s.area()>0 for s in seq)
 maxnew=max(maxnew,max((y-x).area() for x,y in zip(seq,seq[1:])))
 af=[]
 if 'fit' in path.name:
  af=[findhex(obj,5,x) for x in [-17.,0.,17.]];assert max(abs(np.array(af)-[10.3,10.5,10.7]))<.002
 if 'body' in path.name or 'dial' in path.name:
  n=10.3 if '10p3' in path.name else 10.7 if '10p7' in path.name else 10.5
  af=[findhex(obj,12 if 'body' in path.name else 5)];assert abs(af[0]-n)<.002
  assert vol(obj,md.Manifold.cylinder(32,3.15,3.15,96))<1e-6
 if 'body' in path.name:
  p=np.array(sorted([np.round((np.min(x,0)+np.max(x,0))/2,3).tolist() for x in cross(obj,21.95)]))
  assert np.allclose(p,[[-121,0],[-85,-15],[-85,15]])
  for offset in [16,66,77]:
   for sign in [-1,1]:
    block=md.Manifold.cube((1.5,6,18),True).translate((-offset,sign*20,9));assert vol(block,obj)<1e-6
    for val in [-1.1,1.1]:assert vol(md.Manifold.cube((.2,4,17),True).translate((-offset+val,sign*20,9)),obj)>13.5
 if 'dial' in path.name:
  # Sample the radius between the rim and each minor division.
  angles=np.linspace(0,2*np.pi,7200,endpoint=False)
  from shapely import contains_xy
  lines=cross(obj,3.5);outer=max(map(Polygon,lines),key=lambda q:q.area)
  flag=contains_xy(outer,17*np.cos(angles),17*np.sin(angles))
  assert int((flag&~np.roll(flag,1)).sum())==20
 report[path.stem]=dict(尺寸mm=a.extents.round(3).tolist(),截面=h,六角对边mm=[round(j,3) for j in af],体积相对偏差=round(float(abs(m.volume-a.volume)/m.volume),8))
 shapes[path.stem]=obj
assert maxnew<1e-5 and len(report)==8 and pack.body_count==3
for m in pack.split(only_watertight=False):
 assert m.is_volume
 p=min([j for j in ['01_body','02_dial','03_fork']],key=lambda j:abs(shapes[j].volume()-m.volume))
 orig=shapes[p];cc=np.array(orig.bounding_box()).reshape(2,3).mean(axis=0)
 q=manifold(m).translate(cc-m.bounds.mean(axis=0))
 assert (orig-q).volume()+(q-orig).volume()<.1
base=rot(shapes['01_body']);dial=shapes['02_dial'];fork=shapes['03_fork']
shaft=md.Manifold.cylinder(42,3.,3.,96).translate((0,0,-28))
line=md.Manifold.cube((5,1.5,16),True).translate((21.25,0,8))
block0=vol(line,fork.translate((-12,0,0)))
assert abs(block0-82.5)<.001
def fork_at(d):return fork.rotate((0,0,-90)).translate((0,d,0))
for pos in np.linspace(-25,12,186):
 f=fork_at(float(pos))
 for b in [shaft,base,line,dial.translate((0,0,11.4))]:assert vol(f,b)<1e-6
assert vol(fork_at(12),dial.translate((0,0,11)))<1e-6
assert vol(fork_at(12),line)<1e-6
assert abs(fork_at(12).bounding_box()[1]+34)<1e-6
a=import_step(str(root/'设计源文件/Assembly_reset.step'))
hands=[j for j in a.solids() if 8800<j.volume<8900]
assert len(hands)==1 and max(abs(np.array(list(hands[0].bounding_box().min))-[-11,-34,0]))<.001
for k in ['Assembly_reset','Assembly_measure']:
 ass=import_step(str(root/'设计源文件'/(k+'.step')))
 for a,b in combinations(ass.solids(),2):
  i=a&b;assert i is None or abs(i.volume)<.0001
for j in range(181):
 gap=11-j/20
 wh=dial.rotate((0,0,-j*18)).translate((0,0,gap))
 for b in [base,line]:assert vol(wh,b)<1e-6
r={'核验范围':'STEP 与 STL 核对，非切片器或打印机。装配为简化螺纹包络。','单体':report,'合计截面数含备用':layers,'最大新增悬空面积平方毫米':maxnew,'旧叉遮挡检查体积mm3':block0,'新叉遮挡检查体积mm3':0,'横向插入姿态数':186,'转轮按一格推进姿态数':181,'柄端外露mm':11}
print(json.dumps({k:z for k,z in r.items() if k!='单体'},ensure_ascii=False))
(v/'独立装配复核.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf8')
