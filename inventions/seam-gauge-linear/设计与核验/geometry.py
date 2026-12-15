from pathlib import Path
import numpy as np,trimesh as tr,manifold3d as md,json,os
from build123d import import_step
from shapely import Point,Polygon,box
root=Path(__file__).resolve().parents[1];folder=root/'打印件';os.chdir(folder)
out={}
for file in sorted(folder.glob('*.stl')):
 a=tr.load_mesh(file);p=import_step(file.with_suffix('.step').name)
 assert p.is_valid and len(p.solids())==1 and a.is_volume and a.is_watertight and a.body_count==1
 assert abs(p.volume-a.volume)/p.volume<.0005
 assert max(abs(a.extents-np.array(list(p.bounding_box().size))))<.002
 assert abs(a.bounds[0,2])<1e-8
 m=md.Manifold(md.Mesh(vert_properties=np.array(a.vertices,dtype=np.float32),tri_verts=np.array(a.faces,dtype=np.uint32)))
 assert m.status()==md.Error.NoError
 layers=round(a.extents[2]/.2);prev=m.slice(.1)
 for k in range(1,layers):
  now=m.slice(.1+.2*k);assert now.area()>0 and (now-prev).area()<.001
  prev=now
 data={'size_mm':a.extents.round(4).tolist(),'layers':layers,'relative_volume_diff':abs(p.volume-a.volume)/p.volume}
 if 'bridge' in file.name:
  seat=[(-33,0),(87,0),(-33,-32)]
  for z,inner in [(11.5,1.5),(13,3),(14.9,3.3)]:
   pp=[Polygon(x) for x in m.slice(z).to_polygons()];assert len(pp)==6
   for x,y in seat:
    radii=sorted([np.sqrt(g.area/np.pi) for g in pp if g.contains(Point(x,y))])
    assert np.allclose(radii,[inner,5],atol=.015),radii
  data['ball_seats_work_orientation']=[(x,-y) for x,y in seat]
  sec=[Polygon(x) for x in m.slice(5).to_polygons()];perim=max(sec,key=lambda g:g.area)
  hole=next(g for g in sec if g.area<20 and g.contains(Point(0,0)))
  assert abs(np.sqrt(hole.area/np.pi)*2-(2.8 if '28' in file.name else 4.2))<.004
  for d in [9,21,45]:
   for y in [-46,34]:
    assert not perim.contains(Point(d,y)) and all(perim.contains(Point(d+v,y)) for v in [-1.15,1.15])
  # Quasistatic vertical loading, coordinates in use orientation.
  mat=np.array([[1.,1,1],[-33,87,-33],[0,0,32]])
  loads={}
  for lab,x,y in [('printed_body',a.center_mass[0],-a.center_mass[1]),('finger',-18,10),('probe',0,0)]:
   loads[lab]=np.linalg.solve(mat,[1,x,y]).round(6).tolist()
  assert min(loads['finger'])>0 and min(loads['printed_body'])>0 and abs(loads['probe'][2])<1e-10
  data['vertical_fractions_near_far_side']=loads
 out[file.name]=data
os.chdir(root/'设计与核验');asm=import_step('assembly_view_only.step')
assert len(asm.solids())==7 and asm.is_valid
(root/'记录'/'独立几何.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
print('files',len(out),'sections',sum(t['layers'] for t in out.values()),'weights',out['01_bridge_28.stl']['vertical_fractions_near_far_side'])