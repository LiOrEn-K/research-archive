"""Q3 / non-production one-station pilot and grouped print layout in mm.
Run kit_model.py first. Plate coordinates are print coordinates, not the assembly.
"""
from kit_model import *
extra=root/'试打与排版';extra.mkdir(exist_ok=True);log={}
def pilot():
 a=slab(0,68,40,0,19.6)-slab(12,59,18.9,10,21)-hole(40,0,8,-1,11)
 b=slab(0,68,40,19.6,33.8)-slab(10,50,18.9,22,35)-slab(-1,11,12,22,35)
 b-=slab(15,45,9.6,18,23);b-=slab(51,58,9.6,18,35)
 for x,y in itertools.product([16,52],[-14.8,14.8]):
  a+=hole(x,y,6.8,19.5,33.4)
  b-=hole(x,y,7.55,19,35)
 c=slab(32,59,18,10,19)-hole(40,0,6.9,9,20)
 d=upper(0)
 e=hole(40,0,13.6,33,43)-hole(40,0,6.9,32,44)-Pos(40,0,42.75)*Cone(3.45,3.95,.5)
 return [a,b,c,d,e]
def check(kit):
 a,b,c,d,e=kit
 tests=0
 for high,L in [(0,0),(0,20),(0,30),(1,20),(1,30)]:
  for x in [0,5,10,15,20]:
   if not high and L==30 and x:continue
   mov=Pos(-x,0,0)
   V=[a,b,c if L==0 or (high and L==20) else mov*c,mov*d]
   if high:V+=[mov*e]
   if L:V+=[bolt(0,L,x,high*10)]
   for u,v in itertools.combinations(V,2):
    g=u&v;assert not g or abs(g.volume)<1e-5
   tests+=1
 assert (bolt(0,30,2)&a).volume>1
 print('single poses',tests)
 log['pilot_poses']=tests
def plate(key,parts,coords):
 out=[]
 for a,(x,y) in zip(parts,coords,strict=True):
  b=a.copy();b.apply_translation([x,y,0]-b.bounds[0]);assert b.is_volume and b.body_count==1
  for c in out:assert (np.maximum(b.bounds[0],c.bounds[0])-np.minimum(b.bounds[1],c.bounds[1])).max()>=5.95
  out.append(b)
 p=tr.util.concatenate(out);p.export(key+'.stl');m=tr.load_mesh(key+'.stl')
 assert m.body_count==len(parts) and m.is_volume
 log[key]=dict(xyz=m.extents.round(3).tolist(),N=m.body_count,boxes=[v.bounds.round(3).tolist() for v in out],sha=hashlib.sha256(Path(key+'.stl').read_bytes()).hexdigest())
 print(key,m.extents,m.body_count)
if __name__=='__main__':
 os.chdir(extra);kit=pilot();check(kit);m=[]
 for i,v in enumerate(kit):
  assert v.is_valid and len(v.solids())==1
  P,T=v.tessellate(.008,.04);ms=tr.Trimesh(vertices=[list(k) for k in P],faces=T)
  assert abs(ms.volume-v.volume)<.8
  m.append(ms)
 export_step(Compound(children=kit+[bolt(0,30,0,10)]),'pilot_assembly_only.step')
 plate('A_pilot',m,[(0,0),(0,46),(0,92),(0,116),(34,94)])
 plate('B_main',[tr.load_mesh(f) for f in sorted((root/'模型').glob('*.stl'))[:10]],[(0,0),(0,46),(0,92),(0,138),(85,138),(150,138),(0,162),(65,162),(149,162),(0,186)])
 (root/'记录'/'排版.json').write_text(json.dumps(log,indent=2),encoding='utf8')
