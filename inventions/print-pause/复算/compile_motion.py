"""Compile and replay neutral motions, not machine code. Uses only Python stdlib and verified bundled slices."""
from pathlib import Path
from stopplan import solve,pack,rank,U,Z
import math,json,hashlib,csv,sys,io
root=Path(__file__).resolve().parents[1]
db=root/'复算'/'paths.json';evidence=root/'证据'
def read():
 assert hashlib.sha256(db.read_bytes()).hexdigest()==json.loads((evidence/'layers.json').read_text('utf-8'))['trajectory_sha256']
 return json.loads(db.read_text('utf8'))
def bylayer(order='ABC',gap=4):
 d=solve(order,gap,4,7);d.update(plan=[],pauses=[],stops=3,chain=[])
 for k in range(1,47):
  for a in (order if k%2 else order[::-1]):d['plan'].append([a,k])
  if k in U.values():
   j=len(d['pauses'])+1
   d['pauses'].append(dict(stop=j,insert=next(a for a in order if U[a]==k),heights=dict.fromkeys(order,k)))
   d['plan'].append(['!',j])
 return d
# coordinates in microns; extrusion in 1e-5 mm of feedstock. No temperatures or firmware assumptions.
def moves(d,data):
 row=d['row'];xs={a:round(v*1000)for a,v in d['centers'].items()};s=dict.fromkeys(row,0)
 px,py,z=90000,155000,17000;last=None
 yield ('start','-',0,px,py,z,0,0,-1)
 for a,k in d['plan']:
  if a=='!':
   yield ('up','-',k,px,py,17000,0,480,-1)
   px,py,z=90000,155000,17000
   yield ('park','-',k,px,py,z,0,5700,-1)
   yield ('insert',d['pauses'][k-1]['insert'],k,px,py,z,0,0,-1);last=None
   continue
  L=data[a][k-1];zz=k*200
  if last!=a:
   r=max(z,max(s.values())*200+1400,zz+1400)
   if r>z:yield ('up',a,k,px,py,r,0,480,-1)
   px,py=L[0][0]+xs[a],L[0][1]+90000
   yield ('over',a,k,px,py,r,0,5700,-1)
   yield ('down',a,k,px,py,zz,0,480,-1)
  else:
   yield ('next',a,k,px,py,zz,0,480,-1)
   px,py=L[0][0]+xs[a],L[0][1]+90000
   yield ('travel',a,k,px,py,zz,0,L[0][3],-1)
  z=zz
  for x,y,e,f,fan,w in L[1:]:
   px,py=x+xs[a],y+90000
   yield ('line' if e else 'travel',a,k,px,py,z,e,f,fan)
  s[a]=k;last=a
 yield ('up','-',0,px,py,17000,0,480,-1)
 yield ('end','-',0,90000,155000,17000,0,5700,-1)
def replay(d,data,records):
 # Reconstruct layer, workpiece heights and extrusion segments from the motion stream
 # rather than accepting an event plan as a print result.
 row=d['row'];xs,h,t=pack(row,d['gap'],d['low'],d['shoulder'])
 expected={a:[(k,tuple(u[:2]),tuple(b[:5])) for k,L in enumerate(data[a],1)for u,b in zip(L,L[1:]) if b[2]]for a in row}
 idx=dict.fromkeys(row,0);s=idx.copy();fed=0;zlen=empty=loaded=seconds=0;inserted=set();stops=[];xy0=None;prevz=17000
 for seq,(op,a,k,x,y,z,e,f,fan)in enumerate(records):
  assert 0<=x<=180000 and 0<=y<=180000 and 200<=z<=17000
  if xy0 is not None:
   l=math.dist(xy0,(x,y))/1000;dz=abs(prevz-z)/1000
   assert not (l and dz)
   if e:loaded+=l
   else:empty+=l
   zlen+=dz
   if l or dz:seconds+=(l+dz)*60/f
  if op in ('over','park','end'):assert z>=max(s.values())*200+1400 and not e
  elif op=='insert':
   assert (x,y,z)==(90000,155000,17000)
   for u in a:
    assert s[u]==U[u] and u not in inserted
    for v in row:
     if v!=u:assert s[v]<=t[u,v]
    inserted.add(u)
   stops.append((a,dict(s)))
  elif op in ('line','travel','down','next'):
   if op in ('next','down'):
    assert k==s[a]+1;s[a]+=1
    if a in U and k>U[a]:assert a in inserted
   assert k==s[a] and z==k*200
   ox=round(xs[a]*1000)
   for xx,yy in [(x,y),xy0]:
    assert abs(xx-ox)<=11000 and abs(yy-90000)<=11000
   for v in row:
    if v!=a:assert s[v]<=k+h[a,v]
   if e:
    sig=(k,(xy0[0]-ox,xy0[1]-90000),(x-ox,y-90000,e,f,fan))
    assert sig==expected[a][idx[a]]
    idx[a]+=1;fed+=e
  elif op=='up':assert z>=prevz and not e
  else:assert op=='start' and seq==0
  xy0=(x,y);prevz=z
 assert (x,y,z)==(90000,155000,17000) and idx=={u:len(v)for u,v in expected.items()}
 assert stops==[(m['insert'],m['heights'])for m in d['pauses']] and len(stops)==d['stops']
 return dict(order=row,stops=len(stops),segments=sum(idx.values()),feed_mm=fed/1e5,travelXY_mm=round(empty,2),travelZ_mm=round(zlen,2),extrudeXY_mm=round(loaded,2),idealMotionSeconds=round(seconds,2))
def output(p,d,data):
 records=list(moves(d,data));result=replay(d,data,records)
 with p.with_suffix('.csv').open('w',encoding='utf-8-sig',newline='')as f:
  w=csv.writer(f);w.writerow('action part layer_or_stop x_um y_um z_um feed_1e5_mm speed_mm_min fan'.split());w.writerows(records)
 p.with_suffix('.json').write_text(json.dumps(dict(summary=result,**d),indent=1),encoding='utf8')
 return result
if __name__=='__main__':
 data=read()
 if len(sys.argv)>1:
  a,g,h,t,fs=sys.argv[1:];d=solve(a,int(g),int(h),int(t))
  p=Path(fs)
  if p.with_suffix('.csv').exists() or p.with_suffix('.json').exists():raise SystemExit('choose a new output name')
  print(output(p,d,data));print(rank(a,int(g),int(h),int(t))[0])
 else:
  results={}
  for key,d in [('same_Z',bylayer()),('M1',solve()),('tight',solve('ACB',4,4,0)),('tool',solve('ABC',4,4,4)),('middle',solve('ADC',4,3,7))]:
   results[key]=output(evidence/key,d,data)
  print(json.dumps(results,indent=1))
  (evidence/'compare.json').write_text(json.dumps(results,indent=1),encoding='utf8')
