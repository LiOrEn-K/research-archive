"""Parse slicer-generated XY extrusion segments (mm); check bores, layers, envelope.
PrusaSlicer 2.9.4 G1, absolute XYZ, relative E. Run after cut.py from the project folder.
"""
from pathlib import Path
import json,re,hashlib,math
import numpy as np
D=Path(__file__).resolve().parents[1];T=Path.cwd()/'工作/cut/paths';R=D/'记录'
j=lambda f:json.loads((R/f).read_text(encoding='utf8'))
src=j('切片输入.json');sizes=j('几何.json');plates=j('排版.json')
# Local XY target and effective forbidden core (not a dimensional tolerance check)
H={1:[(x,20,2.9,0,10) for x in (40,83,126,169)],
2:[(x,y,2.8,0,14.2) for x in [16,188] for y in [5.2,34.8]]+[(x,20,3.1,0,2.4)for x in (40,83,126,169,20,63,106,149)],
3:[(197.6,20,2.4,0,19.6)],4:[(69,9,2.8,0,11)],5:[(8,9,2.8,0,9),(51,9,2.8,0,9)],
6:[(9,9,2.8,0,21),(52,9,2.8,0,21)],8:[(9,9,2.8,0,11)],
11:[(x,9,2.8,28-h+5,28) for x,h in zip((12.5,55.5,98.5,141.5),(20,30,30,20))],
12:[(40,20,2.9,0,10),(58,66,3.1,0,2.4),(80.5,66,3,0,14.2),(153,8,2.8,0,9),(69,101,2.8,0,11),(154,101,2.8,0,21)]}
H[12]+=[(x,y+116,r,l,t) for x,y,r,l,t in H[11]]
H[12]+=[(x+18,46+y,2.8,0,14.2) for x,y in [(12,5.2),(12,34.8),(38,5.2),(45,34.8)]]
H[12]+=[(x+ox,y+oy,2.8,h-6,h) for ox,oy,h in [(86,0,9.6),(104,46,19.6)] for x,y in [(12,5.2),(12,34.8),(38,34.8),(45,5.2)]]
H[7]=H[5];H[13]=[(x+lo[0],y+lo[1],r,z,t) for i,(lo,hi) in enumerate(plates['B31_main']['boxes'],1)for x,y,r,z,t in H.get(i,[])]
out={};rx=re.compile(r'([XYE])(-?[\d.]+)')
for ent in src:
 i=ent['index'];f=D/ent['file'];raw=(T/ent['name']).read_text(encoding='utf8')
 assert hashlib.sha256(f.read_bytes()).hexdigest()==ent['sha256']
 xyz=sizes[f.stem][0] if i<=11 else plates[f.stem]['xyz']
 z=x=y=0.;lines=[]
 for s in raw.splitlines():
  if s.startswith(';Z:'):z=round(float(s[3:]),4)
  elif s.startswith('G1 '):
   move=dict(rx.findall(s.split(';')[0]));a=float(move.get('X',x));b=float(move.get('Y',y))
   if float(move.get('E',0))>0 and (x!=a or y!=b):lines.append([x,y,a,b,z])
   x,y=a,b
 arr=np.array(lines);zs=np.unique(arr[:,4]);assert np.allclose(zs,np.arange(1,round(xyz[2]*5)+1)*.2)
 bedgap=round(min(arr[:,:4].min(),270-arr[:,:4].max()),3)
 assert bedgap>.3 and ';TYPE:Support' not in raw
 for X,Y,r,lo,hi in H.get(i,[]):
  a=arr[(arr[:,4]>lo+.01)&(arr[:,4]<=hi+.001),:4]
  v=a[:,2:]-a[:,:2];w=np.array([X+135-xyz[0]/2,Y+135-xyz[1]/2])-a[:,:2]
  l=np.clip((w*v).sum(1)/(v*v).sum(1),0,1)
  dist=np.linalg.norm(w-v*l[:,None],axis=1).min()
  assert dist>=r+.20,(i,X,Y,dist)
 vol=float(re.search(r'filament used \[cm3\] = (\S+)',raw)[1])
 tm=re.search(r'estimated printing time \(normal mode\) = (.+)',raw)[1]
 sec=sum(int(n)*{'d':86400,'h':3600,'m':60,'s':1}[t]for n,t in re.findall(r'(\d+)([dhms])',tm))
 out[f.stem]=dict(layers=len(zs),extrusion_segments=len(arr),bed_edge_min_mm=float(bedgap),cleared_core_count=len(H.get(i,[])),cm3=vol,est_g_1_24=round(vol*1.24,2),time_est=tm,seconds=sec)
 print(i,len(zs),tm,vol,round(vol*1.24,2),round(max(25,10+sec/1800+vol*1.24*.035),2),flush=True)
(R/'切片复核.json').write_text(json.dumps(out,indent=2),encoding='utf8')