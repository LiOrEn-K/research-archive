"""Q3.1. CAD + build plates; all in mm, run kit_model.py first."""
from kit_model import *
extra=root/'试打与排版';extra.mkdir(exist_ok=True);log={}
def pilot():
 a=slab(0,80,40,0,19.6)-slab(12,72,18.9,10,21)-hole(40,0,8,-1,11)
 b=slab(0,80,40,19.6,33.8)-slab(10,50,18.9,22,35)-slab(-1,11,12,22,35)
 b+=slab(-18,.1,18,19.6,22)
 b-=slab(15,45,9.6,18,23);b-=slab(55,70,9.6,18,35)
 lids=[]
 for high in [0,1]:
  z=40.4+10*high
  cap=slab(0,52,40,33.8,z+3.0)-slab(11,49,18,32,z)
  lids.append(cap)
 for x,y in [(12,-14.8),(12,14.8),(38,-14.8),(45,14.8)]:
  a+=hole(x,y,6.8,19.5,38.2)
  b-=hole(x,y,7.55,19,35)
  for j in [0,1]:lids[j]-=hole(x,y,7.55,33,39.8)
 c=slab(32,72,18,10,19)-hole(40,0,6.9,9,20)
 d=upper(0)
 e=d+hole(40,0,13.6,32.4,43)
 e-=hole(40,0,6.9,21,44)
 e-=Pos(40,0,42.75)*Cone(3.45,3.95,.5)
 # Fill the internal chamfer of d left by the boolean union
 e+=hole(40,0,12.0,32,33.2)
 e-=hole(40,0,6.9,21,44)
 return [a,b,c,d,e,*lids]
def scene(kit,high,L,x=0):
 a,b,c,d,e,f,g=kit;mov=Pos(-x,0,0)
 V=[a,b,mov*(d,e)[high],(f,g)[high],mov*c if L>=20+10*high else c]
 if L:V+=[bolt(0,L,x,high*10)]
 return V
def check(kit):
 a,b,c,d,e,f,g=kit
 tests=0
 for high,L in [(0,0),(0,20),(0,30),(1,0),(1,20),(1,30)]:
  for x in ([0,1] if (not high and L==30) else range(21)):
   V=scene(kit,high,L,x)
   for u,v in itertools.combinations(V,2):
    if min(min(i,j)-max(k,l) for i,j,k,l in zip(u.bounding_box().max,v.bounding_box().max,u.bounding_box().min,v.bounding_box().min))<1e-6:continue
    q=u&v;assert not q or abs(q.volume)<1e-5,(high,L,x,q.volume)
   tests+=1
 # A 180-degree reversed cap cannot seat on the two different pitches.
 for lid in (f,g):
  assert (a & (Pos(57,0,0)*Rot(0,0,180)*lid)).volume>10
 assert (bolt(0,30,2)&a).volume>1
 assert (bolt(0,30,lift=2)&f).volume>1
 assert (bolt(0,30,lift=7)&f).volume>1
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
  v=(Rot(180,0,0)*v if i in (5,6) else Rot(0,0,90)*v if i==2 else v)
  P,T=v.tessellate(.008,.04);ms=tr.Trimesh(vertices=[list(k) for k in P],faces=T)
  assert abs(ms.volume-v.volume)<.8
  m.append(ms)
 for hi in (0,1):export_step(Compound(children=scene(kit,hi,20+10*hi)),['A_low_assembly.step','A_high_assembly.step'][hi])
 m.append(tr.load_mesh(root/'模型'/'11_control.stl'))
 plate('A31_with_control',m,[(0,0),(0,46),(144,0),(0,92),(85,92),(86,0),(104,46),(0,116)])
 plate('B31_main',[tr.load_mesh(f) for f in sorted((root/'模型').glob('*.stl'))[:10]],[(0,0),(0,46),(0,92),(0,138),(85,138),(150,138),(0,162),(65,162),(149,162),(0,186)])
 (root/'记录'/'排版.json').write_text(json.dumps(log,indent=2),encoding='utf8')
