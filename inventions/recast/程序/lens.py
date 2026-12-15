"""Compressed-gap splice inversion. No clean target, digest or old compressed stream enters search."""
from bench import *
from suffix import ct,np,I,S,alignments,suffixes
lib=ct.CDLL(str(P/'lens.dll'))
V=ct.c_void_p
lib.suffix.argtypes=[S,I,I,I,S,S,I,V,I]
lib.fold.argtypes=[I,I,V,V]
lib.splice_search.argtypes=[I,V,ct.c_uint,S,I,V,I,I]
def anchor(H,d,k=24):
 if len(H)<k:return []
 word=H[-k:];i=d.find(word)
 return [i+k] if i>=0 and d.find(word,i+1)<0 else []
def phases(after,ctx,d,loc):
 p,H,h,m=ctx
 h8=np.frombuffer(H,'u1');old=np.frombuffer(d,'u1')
 for q,n,s in suffixes(after,ctx,4096):
  if not 96<=n<=8192 or n>len(d)-loc+2:continue
  past=s< -n;known=(s>=0)|past
  if past.any()and s.min()+n< -len(H):continue
  w=s.astype('u1');w[past]=h8[s[past]+n]
  good=np.flatnonzero(known)
  if len(good)<24:continue
  starts=alignments(d,w,known,1)
  for r in starts:
   delta=r-loc-n
   if delta< -2 or delta>1536:continue
   k=good[:min(1024,good.searchsorted(len(d)-r))]
   if len(k)<24 or np.count_nonzero(old[r+k] == w[k])<len(k)*.90:continue
   yield q,n,r
def build(after,ctx,q,n,prefix_crc):
 p,H,h,m=ctx
 limit=int.from_bytes(after[-4:],'little')-m
 t=limit-n
 if not 0<t<=4194304 or limit>MAX:return
 lit=bytes(h[0].enc.get(j,(0,0))[1]for j in range(288))
 dis=bytes(h[1].enc.get(j,(0,0))[1]for j in range(32))
 s=np.empty(t,np.int32)
 if lib.suffix(after[:-8],len(after)-8,q,int(h[2]),lit,dis,limit,s.ctypes.data,t)!=t:return
 if s.min()< -n-len(H):return
 tail=s.astype('u1');past=s< -n;var=(s<0)&~past
 tail[past]=np.frombuffer(H,'u1')[s[past]+n]
 tail[var]=0
 goal=int.from_bytes(after[-8:-4],'little')^zlib.crc32(tail,zlib.crc32(bytes(n),prefix_crc))
 M=np.zeros((n,8),np.uint32)
 refs=lib.fold(n,t,s.ctypes.data,M.ctypes.data)
 must(refs==np.count_nonzero(var))
 return goal,M,s,tail,var,refs
def search(M,goal,b,mode=2):
 n=len(M);cap=96;buf=np.empty((cap,4),np.int32)
 must(M.flags.c_contiguous and M.dtype==np.uint32 and M.shape==(n,8))
 count=lib.splice_search(n,M.ctypes.data,goal,b,len(b),buf.ctypes.data,cap,mode)
 must(0<=count<=cap)
 for row in buf[:count]:
  k,i,j,x=map(int,row)
  mid=b[i+x:j+x]if k<0 else x.to_bytes(k,'little')
  part=b[:i]+mid+b[len(b)-n+j:]
  must(len(part)==n)
  yield part,(k,i,j,x)
def replay(before,after,ctx,part,look,q):
 p,H,h,m=ctx;keep=len(before)*8-p
 low=int.from_bytes(before[p//8:],'little')>>(p&7)
 right=int.from_bytes(after[:8],'little')
 z=closebit(transcribe(H,part+look,9),h,keep+4096,keep,low,right)
 if z and z[1]==len(part)and z[2]==q:
  try:plain(before+z[0]+after)
  except (ValueError,zlib.error):return
  return z[0]
def solve(before,after,d,ctx,stats,measure=False):
 if ctx is None or len(after)<9 or len(after)>1<<22:return
 p,H,h,m=ctx;locs=anchor(H,d)
 if not locs:return
 prefs=zlib.decompressobj(31).decompress(before,MAX+1)
 if len(prefs)!=m:return
 prefix_crc=zlib.crc32(prefs);seen=set()
 for l in locs:
  for q,n,r in phases(after,ctx,d,l):
   stats['branches']+=1
   if stats['branches']>48:return
   out=build(after,ctx,q,n,prefix_crc)
   if out is None:continue
   goal,M,s,tail,var,refs=out
   b=d[l:r];delta=len(b)-n
   stats['maps']+=1
   stats['rawslots']+=sum(n-k+1 for k in range(max(0,-delta),3))
   for part,desc in search(M,goal,b):
    if (q,part)in seen:continue
    seen.add((q,part));stats['crc_pass']+=1
    if stats['crc_pass']>64:return
    gap=np.frombuffer(part,'u1');tail[var]=gap[s[var]+n]
    must(zlib.crc32(tail,zlib.crc32(part,prefix_crc))==int.from_bytes(after[-8:-4],'little'))
    packet=replay(before,after,ctx,part,tail[:320].tobytes(),q)
    if not packet:continue
    meta=dict(op=desc,delta=delta,n=n,q=q,src=l,after_bytes=len(tail),references=refs)
    if measure:
     dif=[]
     for track in (d[l:l+n], d[r-n:r]):
      if len(track)==n:
       a=np.frombuffer(track,'u1');w=tail.copy();w[var]=a[s[var]+n]
       dif.append([int(np.count_nonzero(a!=gap)),int(np.count_nonzero(tail!=w)),zlib.crc32(w)!=zlib.crc32(tail)])
     meta.update(track=dif,unseen=part not in d,unseen_patch=part[desc[1]:desc[2]].hex() if desc[0]>0 else '')
    yield packet,meta