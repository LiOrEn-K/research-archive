"""Stand-alone parser for the two static shop drafts. Tests do not model firmware-internal moves."""
import math,json,re,hashlib
from pathlib import Path
r=Path(__file__).resolve().parents[1];raw=json.loads((r/'复算/paths.json').read_text('utf8'))
U={'A':26,'B':31,'C':36};cx={'A':55,'B':125,'C':195}
def test(lines,plan):
 assert lines.count('M601')==len(plan)
 first=lines.index('; BEGIN BODY');last=lines.index('; END BODY')
 assert 'M200 D0'in lines[:first] and 'M220 S100'in lines[:first] and 'M221 S95'in lines[:first]
 assert 'G28 W'in lines[:first]and 'G80'in lines[:first] and 'M83'in lines[:first]
 assert 'M104 S0'in lines[last:]and 'M140 S0'in lines[last:]and lines[-1]=='M84'
 count=dict.fromkeys(U,0);used=set();stops=[];parts=[];segments=0;actual=[];extr=0
 X,Y,Z=125,170,17;pull=1;minGap=999;maxrate=0
 lastk=0;part=None
 for line in lines[first+1:last]:
  if line.startswith('; BODY '):
   _,_,part,_,num=line.split();lastk=int(num)
   assert count[part]+1==lastk and (lastk<=U[part] or part in used)
   count[part]=lastk
   parts.append((part,lastk))
   continue
  if line.startswith(';'):continue
  if line=='M601':
   assert pull==1 and (X,Y,Z)==(125,170,17)
   take=plan[len(stops)]
   for a in take:assert a not in used and count[a]==U[a];used.add(a)
   stops.append(list(count.values()));continue
  if not line.startswith('G1 '):
   assert line in ['G90','M83','G92 E0','M400','M109 S210','M104 S210','M106 S128','M106 S255','M107']or line.startswith('M117 ')
   continue
  vals={s[0]:float(s[1:])for s in line.split()[1:]};assert vals.keys()<=set('XYZEF')
  x,y,z,e,f=[vals.get(a,b)for a,b in zip('XYZEF',[X,Y,Z,0,0])]
  assert .2<=z<=17 and 5<=x<=245 and 5<=y<=205 and 0<f<=6000
  if 'Z'in vals:assert f<=480 and x==X and y==Y and not e and pull==1
  if e and (x,y)==(X,Y):
   assert abs(e)==.8 and f==2100;pull+=1 if e<0 else -1;assert pull in(0,1)
  elif e:
   assert not pull and e>0 and round(z*5)==lastk and z==lastk/5
   for xx,yy in [(X,Y),(x,y)]:assert abs(xx-cx[part])<=11.001 and abs(yy-105)<=11.001
   u=round((X-cx[part])*1000);v=round((Y-105)*1000)
   actual.append((part,lastk,u,v,round((x-cx[part])*1000),round((y-105)*1000),round(e*1e5),int(f)))
   segments+=1;extr+=round(e*1e5)
   maxrate=max(maxrate,e*math.pi*.875**2*f/60/math.dist([X,Y],[x,y]))
  if (x,y)!=(X,Y):
   within=any(max(abs(x-q),abs(X-q),abs(Y-105),abs(y-105))<=11.001 for q in cx.values())
   if not within:
    assert pull and not e and z>=max(count.values())/5+1.39999
    minGap=min(minGap,z-max(count.values())/5)
  X,Y,Z=x,y,z
 assert set(U)==used and all(n==46 for n in count.values()) and len(parts)==138
 expected=[]
 for a,k in parts:
  L=raw[a][k-1]
  for p,q in zip(L,L[1:]):
   if q[2]:expected.append((a,k,*p[:2],*q[:4]))
 assert actual==expected and len(actual)==20340
 return dict(layers=len(parts),pauses=stops,segments=segments,nominal_feed_mm=extr/1e5,min_external_lift=round(minGap,4),peak_mm3sec_before_flow_factor=round(maxrate,3))
if __name__=='__main__':
 log={}
 for key,p in [('R0_control',['A','B','C']),('R1_joint',['CBA'])]:
  file=r/'店家样单'/(key+'.gcode.txt')
  lines=file.read_text(encoding='ascii').splitlines()
  log[key]=test(lines,p);log[key]['hash']=hashlib.sha256(file.read_bytes()).hexdigest()
 bad=['\n'.join(lines).replace('M601\n','',1),'\n'.join(lines).replace('; BODY A LAYER 27\nG1 Z5.4 F480','; BODY A LAYER 27\nG1 Z5.6 F480',1),'\n'.join(lines).replace('G1 E0.8 F2100','G1 E0.7 F2100',1),'\n'.join(lines).replace('G1 Z17 F480\nG1 X125 Y170 F5700\n; STOP','G1 Z6 F480\nG1 X125 Y170 F5700\n; STOP',1)]
 for src in bad:
  try:test(src.splitlines(),['CBA'])
  except AssertionError:continue
  raise RuntimeError('a fault was not found')
 log['negative_tests']=4
 (r/'证据/机型文本复核.json').write_text(json.dumps(log,indent=1),encoding='utf8');print(log)