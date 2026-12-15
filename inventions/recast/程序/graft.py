"""Sector recovery, single ordinary gzip member. All bit positions include its header.
Only donors are decoded intact. The repair API takes two disjoint bytes objects."""
from pathlib import Path
from bisect import bisect_left,bisect_right
from collections import defaultdict
import zlib,struct,hashlib,sys
if not __debug__:raise SystemExit('Use regular Python without -O')
MAX=32<<20
L=(3,4,5,6,7,8,9,10,11,13,15,17,19,23,27,31,35,43,51,59,67,83,99,115,131,163,195,227,258)
X=(0,)*8+tuple(j for j in range(1,6) for i in range(4))+(0,)
Y=tuple(max(0,i//2-1)for i in range(30))
D=[1]
for n in Y:D.append(D[-1]+(1<<n))
def must(b):
 if not b:raise ValueError('bad member')
def head(s):
 must(s[:3]==b'\x1f\x8b\x08' and s[3]<32)
 j=10
 if s[3]&4:j+=2+int.from_bytes(s[10:12],'little')
 for mask in (8,16):
  if s[3]&mask:j=s.index(0,j)+1
 if s[3]&2:
  must(int.from_bytes(s[j:j+2],'little')==zlib.crc32(s[:j])&65535);j+=2
 return j
def plain(s):
 z=zlib.decompressobj(31);v=z.decompress(s,MAX+1)
 must(z.eof and not z.unused_data and not z.unconsumed_tail and len(v)<=MAX)
 return v
class Bits:
 def __init__(self,b):
  self.pos=head(b)*8;self.end=len(b)*8;self.s=b+b'\0'*8
 def get(self,n):
  p=self.pos;self.pos+=n
  if self.pos>self.end:raise EOFError
  return (struct.unpack_from('<I',self.s,p>>3)[0]>>(p&7))&((1<<n)-1)
class Codes:
 def __init__(self,lens):
  self.enc={};top=max(lens);self.mask=(1<<top)-1;self.look=[(-1,0)]*(1<<top)
  c=0
  for n in range(1,top+1):
   c*=2
   for sym,x in enumerate(lens):
    if x!=n:continue
    must(c<1<<n)
    v=int(format(c,'0%db'%n)[::-1],2);c+=1
    self.enc[sym]=(v,n)
    for k in range(v,1<<top,1<<n):self.look[k]=(sym,n)
 def take(self,b):
  p=b.pos;v,n=self.look[(struct.unpack_from('<I',b.s,p>>3)[0]>>(p&7))&self.mask]
  b.pos+=n
  if b.pos>b.end or (not n and p+15>b.end):raise EOFError
  if v<0:raise ValueError('symbol')
  return v
fixed=(Codes([8]*144+[9]*112+[7]*24+[8]*8),Codes([5]*32))
def readbook(b,kind):
 if kind==1:return fixed
 must(kind==2)
 u=b.get(5)+257;w=b.get(5)+1;num=b.get(4)+4
 a=[0]*19
 for t in (16,17,18,0,8,7,9,6,10,5,11,4,12,3,13,2,14,1,15)[:num]:a[t]=b.get(3)
 c=Codes(a);r=[]
 while len(r)<u+w:
  j=c.take(b)
  if j<16:r.append(j)
  elif j==16:r.extend([r[-1]]*(3+b.get(2)))
  elif j==17:r.extend([0]*(3+b.get(3)))
  else:r.extend([0]*(11+b.get(7)))
 must(u+w==len(r)and r[256])
 return Codes(r[:u]),Codes(r[u:])
def emit(buf,t):
 sym,n,d=t
 if sym<256:buf.append(sym)
 else:
  must(0<d<=min(32768,len(buf)))
  s=len(buf)-d;piece=buf[s:s+min(n,d)]
  buf.extend(piece if d>=n else (piece*((n+d-1)//d))[:n])
def tokens(b,h):
 sym=h[0].take(b)
 if sym<=256:return (sym,1,0)
 j=sym-257;n=L[j]+b.get(X[j]);ds=h[1].take(b)
 return (sym,n,D[ds]+b.get(Y[ds]))
def pack(t,h):
 sym,n,d=t
 bits,k=h[0].enc[sym]
 if d:
  ix=sym-257;bits|=(n-L[ix])<<k;k+=X[ix]
  j=bisect_right(D,d)-1;w,l=h[1].enc[j]
  bits|=w<<k;k+=l;bits|=(d-D[j])<<k;k+=Y[j]
 return bits,k
def records(src):
 b=Bits(src);out=bytearray();last=False
 while not last:
  last=b.get(1);kind=b.get(2)
  if not kind:
   b.get((-b.pos)&7);k=b.get(16);must(k+b.get(16)==65535)
   for _ in range(k):
    p=b.pos;c=b.get(8)
    yield p,b.pos,len(out),(c,1,0),None,out
    out.append(c)
  else:
   h=(*readbook(b,kind),last)
   while True:
    p=b.pos
    try:t=tokens(b,h)
    except EOFError:
     yield p,b.end+1,len(out),None,h,out
     return
    yield p,b.pos,len(out),t,h,out
    if t[0]==256:break
    emit(out,t)
    must(len(out)<=MAX)
 return
class Donor:
 def __init__(self,src):
  self.t=[];self.starts=[];self.src=src;self.data=plain(src);must(bool(self.data))
  for p,e,m,t,h,o in records(src):
   must(t is not None)
   if t[0]!=256:self.t.append(t);self.starts.append(m)
  must(o==self.data)
 def anchors(self,prev):
  n=32
  if len(prev)<n:return
  key=prev[-n:];off=0
  for _ in range(24):
   loc=self.data.find(key,off)
   if loc<0:break
   off=loc+1;i=loc+n;j=bisect_left(self.starts,i)
   if j<len(self.starts)and self.starts[j]==i:yield j
def contexts(src,cuts):
 # For batch measurement stream once, offer the last fully decoded prefix BEFORE its next command.
 cuts=iter(cuts);cut=next(cuts,None)
 try:
  for p,e,m,t,h,o in records(src):
   while cut is not None and cut*8<e:
    yield cut,None if cut*8<p or not h else (p,bytes(o[-32768:]),h,m)
    cut=next(cuts,None)
   if cut is None:break
 except (EOFError,IndexError,ValueError,struct.error):pass
 while cut is not None:
  yield cut,None;cut=next(cuts,None)
def eqmatch(history,d,word):
 if len(history)<d:return False
 return history[len(history)-d:len(history)-d+min(d,len(word))]==word[:d] and (len(word)<=d or word[d:]==word[:-d])
def nearest(history,word):
 # Most recent valid backward copy, including overlapping distance.
 n=len(history)
 spot=(history+word[:-1]).rfind(word,max(0,n-32768))
 return n-spot if spot>=0 else 0
def recover(before,after,width,donor,context,methods=('native','relocate','recent')):
 result=dict(anchors=0,tested=0,passed=0,claims={},hypotheses={})
 if context is None:return result
 p,initial,h,m=context
 start=len(before)*8;bound=start+8*width;raw=before[p>>3:]
 keep=start-p
 left=int.from_bytes(raw,'little')>>(p&7)
 right=int.from_bytes(after[:8],'little')
 seen={}
 for ix in donor.anchors(initial):
  result['anchors']+=1
  for mode in methods:
   buf=bytearray(initial);code=bits=changed=0;why='end'
   for j in range(ix,len(donor.t)):
    sym,n,d=donor.t[j];t=donor.t[j]
    if d and mode!='native':
     begin=donor.starts[j];word=donor.data[begin:begin+n]
     if mode=='recent' or not eqmatch(buf,d,word):
      new=nearest(buf,word)
      if not new:why='absent';break
      changed+=new!=d;t=(sym,n,new)
    try:
     b,k=pack(t,h)
     if mode!='native':emit(buf,t)
    except (KeyError,ValueError):why='unencodable';break
    code|=b<<bits;bits+=k
    if bits>=keep and (code&((1<<keep)-1))!=left:why='prefix';break
    if bits+p<bound:continue
    extra=bits+p-bound
    if (code>>(keep+8*width))!=right&((1<<extra)-1):why='suffix';break
    payload=((code>>keep)&((1<<(8*width))-1)).to_bytes(width,'little')
    if payload not in seen:
     result['tested']+=1
     try:
      plain(before+payload+after);ok=True
     except (ValueError,zlib.error):ok=False
     seen[payload]=ok;result['passed']+=ok
    if seen[payload]:
     result['claims'].setdefault(payload,[]).append((mode,donor.starts[ix],changed,extra,keep,j-ix+1))
     why='ok'
    else:why='crc'
    break
   result['hypotheses'].setdefault(mode,[]).append(why)
 return result
def apply(before,after,donor,width=512,methods=('native','relocate','recent')):
 must(0<width<=4096 and len(after)>=8 and len(before)>10)
 ctx=next(contexts(before,[len(before)]))[1]
 return recover(before,after,width,donor,ctx,methods)
