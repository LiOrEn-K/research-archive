"""Two matched shop review candidates. Original Prusa MK3S+ ONLY, SD, PLA, 0.4, stock single extruder.
Review text, not a firmware test. No network or device operations. Coordinates translated by +35,+15 mm.
"""
from compile_motion import read,moves,solve,bylayer,replay,root
import json,math
from pathlib import Path
out=root/'店家样单'
pre="""; ORIGINAL PRUSA MK3S+ ONLY | REVIEW TEXT | SD | PLA | 0.4 | confirm M601 resume
M862.3 P "MK3S"
M862.1 P0.4
G21
G90
M83
M200 D0
M220 S100
M221 S100
M107
M104 S215
M140 S60
M190 S60
M109 S215
G28 W
G80
G1 Z0.2 F480
G1 Y-3 F1000
G92 E0
G1 X60 E9 F1000
G1 X100 E12.5 F1000
G92 E0
M221 S95
G1 E-0.8 F2100
G1 Z17 F480
G1 X125 Y170 F5700
; BEGIN BODY"""
post="""; END BODY
M400
M104 S0
M140 S0
M107
G1 Z35 F480
G1 X10 Y200 F3000
M400
M221 S100
M84"""
def fmt(num):return ('%.5f'%num).rstrip('0').rstrip('.')
def build(d,key,data):
 assert d['gap']==48 and d['row']=='ABC'
 stream=list(moves(d,data));stat=replay(d,data,stream)
 L=[pre];retracted=True;cooled=False;blower=0
 xx,yy,zz=125,170,17
 def pull():
  nonlocal retracted
  if not retracted:L.append('G1 E-0.8 F2100');retracted=True
 for op,a,k,x,y,z,e,f,fan in stream:
  X=x/1000+35;Y=y/1000+15;Z=z/1000
  assert 5<=X<=245 and 5<=Y<=205 and .2<=Z<=17
  if op=='start':continue
  if op=='insert':
   assert retracted and (X,Y,Z)==(125,170,17)
   L.extend(['; STOP %d INSERT '%k+a,'M400','M117 M4 in '+a,'M601','G90','M83','G1 Z17 F480','G1 X125 Y170 F5700','M109 S210','M106 S255']);blower=255
   continue
  if op in ('up','next','down'):
   pull()
   if op!='up':
    L.extend(['G92 E0','; BODY '+a+' LAYER '+str(k)])
    if k>=2 and not cooled:
     L.append('M104 S210');cooled=True
   L.append('G1 Z'+fmt(Z)+' F480')
  else:
   if not e and (op!='travel' or math.hypot(X-xx,Y-yy)>=1.4):pull()
   if e:
    newfan=0 if k==1 else 128 if k==2 else 255
    if blower!=newfan:
     L.append('M106 S'+str(newfan) if newfan else 'M107');blower=newfan
    if retracted:L.append('G1 E0.8 F2100');retracted=False
   assert Z==zz
   L.append('G1 X'+fmt(X)+' Y'+fmt(Y)+(' E'+fmt(e/100000) if e else '')+' F'+str(f))
  xx,yy,zz=X,Y,Z
 assert retracted
 L.append(post);(out/(key+'.gcode.txt')).write_text('\n'.join(L)+'\n',encoding='ascii')
 return stat
if __name__=='__main__':
 data=read();q={}
 for k,d in [('R0_control',bylayer('ABC',48)),('R1_joint',solve('ABC',48,4,7))]:
  q[k]=build(d,k,data)
 print(q);(root/'证据'/'shop.json').write_text(json.dumps(q,indent=1),encoding='utf8')
