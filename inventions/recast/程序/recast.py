from graft import *
import collections
def positions(hist,data):
 if len(hist)<32:return
 start=0
 for i in range(24):
  j=data.find(hist[-32:],start)
  if j<0:return
  yield j+32
  start=j+1
def transcribe(history,new,level):
 # Temporary dictionary. It is never emitted into the replacement.
 src=zlib.compressobj(level,zlib.DEFLATED,-15,zdict=history)
 b=Bits(b'\x1f\x8b\x08'+bytes(7)+src.compress(new)+src.flush())
 final=0
 while not final:
  final=b.get(1);kind=b.get(2)
  if not kind:
   b.get((-b.pos)&7);k=b.get(16);must(k+b.get(16)==65535)
   for j in range(k):yield b.get(8),1,0
  else:
   h=readbook(b,kind)
   while True:
    t=tokens(b,h)
    if t[0]==256:break
    yield t
def closebit(stream,h,goal,a,left,right):
 code=bits=used=0
 for j,t in enumerate(stream):
  try:b,k=pack(t,h)
  except KeyError:return
  code|=b<<bits;bits+=k
  used+=t[1]
  if bits>=a and code&((1<<a)-1)!=left:return
  if bits<goal:continue
  more=bits-goal
  if (code>>goal)!=right&((1<<more)-1):return
  packet=((code>>a)&((1<<(goal-a))-1)).to_bytes((goal-a)//8,'little')
  return packet,used,more,j+1
def fix(before,after,data,ctx,levels=(9,),total=6144,active=None):
 if ctx is None:return {}
 p,init,h,m=ctx
 start=len(before)*8;keep=start-p;goal=keep+4096
 left=int.from_bytes(before[p//8:],'little')>>(p&7);right=int.from_bytes(after[:8],'little')
 ok={}
 for l in positions(init,data):
  for lev in levels:
   trial=closebit(transcribe(init,data[l:l+total],lev),h,goal,keep,left,right)
   if not trial:continue
   patch,n,more,j=trial
   try:plain(before+patch+after)
   except (zlib.error,ValueError):continue
   ok.setdefault(patch,[]).append([lev,l,n,j,more,keep])
   break
 return ok
def repair(before,after,donor):
 if len(before)<10 or len(after)<9 or len(before)+len(after)>MAX:raise ValueError('unsupported size')
 out=plain(donor)
 return fix(before,after,out,next(contexts(before,[len(before)]))[1])
