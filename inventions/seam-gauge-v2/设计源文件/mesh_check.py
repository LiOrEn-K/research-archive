"""在发布包中运行：逐件检查 STL，并生成一个不含试片的三件排版 STL。"""
from pathlib import Path
import numpy as np
import trimesh as tr
import manifold3d as md
import json
base=Path(__file__).resolve().parents[1];dr=base/'打印件';names=['00_fit','01_body','02_dial','03_fork']
res=[];main=[]
for name in names:
 mesh=tr.load_mesh(dr/(name+'.stl'))
 assert mesh.is_volume and mesh.body_count==1 and mesh.is_watertight and mesh.is_winding_consistent
 assert np.isclose(mesh.bounds[0,2],0) and max(mesh.extents)<=160.001
 x=md.Manifold(md.Mesh(vert_properties=np.array(mesh.vertices,dtype=np.float32),tri_verts=np.array(mesh.faces,dtype=np.uint32)))
 assert x.status()==md.Error.NoError
 count=round(mesh.extents[2]/.2);assert abs(count*.2-mesh.extents[2])<1e-4
 prev=None;adds=[]
 for k in range(count):
  sec=x.slice(.1+.2*k);assert sec.area()>0
  if prev is not None:adds.append((sec-prev).area())
  prev=sec
 assert max(adds)<.001,(name,max(adds))
 res.append({'文件':name,'毫米':np.round(mesh.extents,3).tolist(),'封闭单体':True,'网格体积cm3':round(float(mesh.volume)/1000,4),'截面数':count,'新增悬出面积最大值mm2':float(max(adds))})
 if name!='00_fit':
  dest={'01_body':(90,60),'02_dial':(58,120),'03_fork':(123,120)}[name]
  mesh.apply_translation([*(np.array(dest)-mesh.bounds.mean(axis=0)[:2]),0]);main.append(mesh)
packed=tr.util.concatenate(main);path=dr/'10_three_parts_180.stl';packed.export(path)
again=tr.load_mesh(path);assert again.body_count==3 and again.is_volume and (again.bounds[0,:2]>=8).all() and (again.bounds[1,:2]<=172).all()
for i,m in enumerate(main):
 for n in main[:i]:
  assert max(np.maximum(m.bounds[0,:2]-n.bounds[1,:2],n.bounds[0,:2]-m.bounds[1,:2]))>=6
report={'说明':'0.2 mm 层高中点水平几何截面，不是实际切片机刀路或物理打印结果。','单件':res,'三件排版范围mm':np.round(again.bounds,4).tolist()}
(base/'试验记录'/'STL核验.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
print(report)
