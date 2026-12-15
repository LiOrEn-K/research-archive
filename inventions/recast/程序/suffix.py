"""Run a right-to-left source survey and a left-to-right compressed reconstruction.
No reference bytes inside the lost interval. Restricted to a single gzip member."""
from recast import *
import ctypes as ct, numpy as np, re,collections
I=ct.c_int;S=ct.c_char_p
lib=ct.CDLL(str(Path(__file__).resolve().with_suffix('.dll')))
lib.suffix.argtypes=[S,I,I,I,S,S,I,ct.POINTER(I),I]
def suffixes(after,ctx,cap):
 p,init,h,m=ctx
 if not(8<len(after)<=(1<<22)):return
 n=int.from_bytes(after[-4:],'little')-m
 if not 0<n<=MAX:return
 lit=bytes(h[0].enc.get(j,(0,0))[1]for j in range(288))
 dis=bytes(h[1].enc.get(j,(0,0))[1]for j in range(32))
 body=after[:-8];tmp=(I*cap)()
 for q in range(48):
  r=lib.suffix(body,len(body),q,int(h[2]),lit,dis,n,tmp,cap)
  if r<0 or not 0<n-r<=16384:continue
  yield q,n-r,np.ctypeslib.as_array(tmp)[:min(cap,r)].copy()
def alignments(data,w,known,n):
 # Get a post-gap registration from the longest knowable streaks.
 mask=known.tobytes();starts={}
 for m in sorted(re.finditer(b'\x01{7,}',mask),key=lambda v:v.start()-v.end())[:5]:
  i=m.start();word=w[i:min(m.end(),i+32)].tobytes();start=0
  for _ in range(4):
   z=data.find(word,start)
   if z<0:break
   start=z+1;anchor=z-i
   if anchor>=n:starts[anchor]=starts.get(anchor,0)+1
 return starts
def candidates(before,after,d,ctx,cap=4096):
 if ctx is None:return
 p,init,h,m=ctx;hist=np.frombuffer(init,'u1');don=np.frombuffer(d,'u1')
 left=list(positions(init,d));goal=len(before)*8+4096-p
 a=len(before)*8-p;low=int.from_bytes(before[p//8:],'little')>>(p&7)
 right=int.from_bytes(after[:8],'little')
 seen=set();cache={}
 for q,n,s in suffixes(after,ctx,cap):
  # Signed references are distances before the hypothetical intact stream.
  idx=s+n
  past=idx<0
  if np.any(idx[past]<-len(init)):continue
  known=(s>=0)|past
  w=s.astype(np.uint8);w[past]=hist[idx[past]]
  good=np.flatnonzero(known)
  if len(good)<32:continue
  starts=alignments(d,w,known,n)
  opts=list(dict.fromkeys([i+n for i in left]+list(starts)))
  missing=np.flatnonzero(~known)
  for r in opts:
   if r>len(d)or r<n:continue
   k=good[good<len(d)-r]
   if len(k)<32:continue
   confidence=np.count_nonzero(don[r+k]==w[k])/len(k)
   if confidence<.65:continue
   l=r-n;new=d[l:r+320]
   if len(new)<n:continue
   variant=[(new,0,0)]
   mm=missing[missing<len(d)-r]
   if len(mm):
    where=idx[mm];values=don[mm+r]
    bad=values!=don[l+where]
    if np.any(bad):
     pos=where[bad];bits=values[bad]
     rebuilt=bytearray(new)
     patched=np.frombuffer(rebuilt,'u1')
     patched[pos]=bits
     if np.all(patched[where]==values):
      variant.append((bytes(rebuilt),int(np.count_nonzero(patched[:n]!=don[l:r])),int(np.count_nonzero(bad))))
   for part,changes,writes in variant:
    if part not in cache:cache[part]=closebit(transcribe(init,part,9),h,goal,a,low,right)
    proposal=cache[part]
    if not proposal:continue
    packet,used,extra,j=proposal
    if used!=n or extra!=q:continue
    if packet in seen:continue
    seen.add(packet)
    try:plain(before+packet+after)
    except (ValueError,zlib.error):continue
    yield packet,dict(left=l in left,right=r in starts,src=l,known=len(k),phase=q,n=n,changed=changes,observations=writes,confidence=round(confidence,6),kept=a)
def repair(before,after,donor):
 if not (10<=len(before)and len(after)>=9 and len(before)+len(after)+512<=1<<22):raise ValueError('unsupported input bounds')
 return dict(candidates(before,after,plain(donor),next(contexts(before,[len(before)]))[1]))
