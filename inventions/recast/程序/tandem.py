"""Two erased sectors. The intact middle is a symbolic copy program, not clean plaintext."""
from lens import *
from multi import physical,verify_manifest
bridge=ct.CDLL(str(P/'bridge.dll')).bridge
bridge.argtypes=[I,V,ct.c_uint,S,I,V,I,S,I,I,I,V,I,V,I]
def midstream(raw,q,h):
 b=Bits(b'\x1f\x8b\x08'+bytes(7)+raw);b.pos+=q
 sy=[]
 while len(sy)<=14600:
  pos=b.pos
  try:t=tokens(b,h)
  except EOFError:return np.array(sy,'i'),h,b.end-pos
  v,k,d=t
  if v<256:sy.append(v)
  elif v==256:
   if h[2]:return
   last=b.get(1);kind=b.get(2)
   if not kind:return
   h=(*readbook(b,kind),last)
  else:
   for i in range(k):
    j=len(sy)-d;sy.append(j if j<0 else sy[j])
def register(d,s,origin):
 w=s.astype('u1');known=s>=0
 rows=alignments(d,w,known,1)
 good=np.flatnonzero(known)
 if len(good)<20:return
 for o in rows:
  if o<=origin+95 or o>=len(d):continue
  k=good[:min(512,good.searchsorted(len(d)-o))]
  if len(k)<20:continue
  if np.count_nonzero(np.frombuffer(d,'u1')[o+k] == w[k])>=.90*len(k):yield o
def ends(d,s,origin):
 t=len(s);n=min(512,t);u=s[:n];v=s[-n:]
 first=list(register(d,u,origin))or list(register(d,s,origin))
 for end in first[:2]:
  poss=[o+n for o in register(d,v,origin) if abs(o+n-end-t)<=1024]
  for nxt in list(dict.fromkeys(poss+[end+t]))[:2]:
   if nxt+96<len(d):yield end,nxt
def tablekey(h):
 return tuple(tuple(v.enc.items())for v in h[:2]),h[2]
def getpatch(before,ctx,part,look,q,after):
 p,H,h,m=ctx;keep=len(before)*8-p
 w=closebit(transcribe(H,part+look,9),h,keep+4096,keep,
         int.from_bytes(before[p//8:],'little')>>(p&7),int.from_bytes(after[:8],'little'))
 if w and w[1:3]==(len(part),q):return w[0]
def joint(M,goal,H,s,b,k,e,brute=False):
 out=np.empty((256,2),np.int32);c=np.empty(3,np.int32)
 must(M.flags.c_contiguous and M.dtype==np.uint32 and M.shape==(len(M),8)and s.dtype==np.int32 and s.flags.c_contiguous)
 cnt=bridge(len(M),M.ctypes.data,goal,H,len(H),s.ctypes.data,len(s),b,len(b),k,e,out.ctypes.data,256,c.ctypes.data,int(brute))
 must(0<=cnt<=256)
 return [tuple(map(int,w))for w in out[:cnt]],tuple(map(int,c))
def resolve(s,hist):
 tail=s.astype('u1');mask=s<0
 if mask.any():
  must(s.min()>=-len(hist));tail[mask]=np.frombuffer(hist,'u1')[s[mask]]
 return tail.tobytes()
def dual(before,mid,after,d,st,check=None,allow=(1,2,3,4,5,6)):
 if not 512<=len(mid)<=4096 or len(after)<9 or len(before)<10:return
 ctx=next(contexts(before,[len(before)]))[1]
 if not ctx:return
 p,H,h,m=ctx;locs=anchor(H,d)
 if not locs:return
 l=locs[0]
 plainpre=zlib.decompressobj(31).decompress(before,MAX+1)
 if len(plainpre)!=m:return
 cr=zlib.crc32(plainpre);groups=collections.defaultdict(list)
 for q1 in range(48):
  try:v=midstream(mid,q1,h)
  except (EOFError,ValueError,IndexError,struct.error):continue
  if not v:continue
  s,h2,a=v
  for end,nxt in ends(d,s,l):
   if end+len(s)+96<len(d)and end-l<8200:
    groups[tablekey(h2)].append((q1,s,h2,a,end,nxt))
 st['middle']=sum(map(len,groups.values()));seen=set()
 for g in groups.values():
  h2=g[0][2];dummy=(p,H,h2,m)
  for q2,N,z in suffixes(after,dummy,4096):
   if N<300:continue
   good=np.flatnonzero(z>=0)[:64]
   if len(good)<12:continue
   buf=np.frombuffer(d,'u1')
   arr=None;cache={}
   for q1,s,tab,a,end,nxt in g:
    t=len(s)
    shift=nxt-end-t
    # Distinct donor anchors at the two ends of the bridge. This stretch
    # belongs to the received stream, so its donor length need not equal t.
    if shift not in cache:
     cache[shift]=[]
     for delta in sorted(set(a1+a2 for a1 in allow for a2 in allow)):
      R=l+N+shift+delta
      k=good[good<len(d)-R]
      if R<=l or len(k)<12 or np.count_nonzero(buf[R+k] == z[k])<.76*len(k):continue
      cache[shift].append((R,delta))
    for R,delta in cache[shift]:
     if R<=nxt:continue
     if arr is None:
      arr=build(after,dummy,q2,N,cr)
      st['maps']+=1
      if not arr:break
     goal,M,S,_,_,_=arr
     b=d[l:end]+bytes(t)+d[nxt:R]
     for e in allow:
      if delta-e not in allow:continue
      k=end-l-e;u=k+t;v=N-u
      if not(96<=k<=8192 and 96<=v<=8192)or s.min()< -k-len(H):continue
      if st['joins']>=45000:return
      rows,(A,B,links)=joint(M,goal,H,s,b,k,e)
      st.update(joins=1,product=A*B,keys=A+B,crc_pairs=len(rows))
      for i,j in rows:
       first=b[:i]+b[i+e:k+e];second=b[u+e:u+e+j]+b[u+delta+j:]
       assert len(first)==k and len(second)==v
       mark=q1,q2,first,second
       if mark in seen:continue
       seen.add(mark)
       if len(seen)>128:return
       middle=resolve(s,H+first)
       data=first+middle+second
       post=resolve(S,H+data)
       must(zlib.crc32(post,zlib.crc32(data,cr))==int.from_bytes(after[-8:-4],'little'))
       packet=getpatch(before,ctx,first,(middle+second)[:320],q1,mid)
       if packet is None:continue
       before2=before+packet+mid
       newctx=(len(before2)*8-a,(H+first+middle)[-32768:],tab,m+u)
       packet2=getpatch(before2,newctx,second,post[:320],q2,after)
       if packet2 is None:continue
       try:must(plain(before2+packet2+after)==plainpre+data+post)
       except (ValueError,zlib.error):continue
       ref=S+N;inmid=(S<0)&(ref>=k)&(ref<u)
       x0=ref[inmid]-k;via=int(np.count_nonzero((s[x0]<0)&(s[x0]>=-k)))
       cross=int(np.count_nonzero((ref>=0)&(ref<k)))
       z0=ref[(ref>=0)&(ref<k)]
       new=first not in d,second not in d
       refs=[links,cross,via]
       fixed=[]
       for a1 in (b[:k],b[e:e+k]):
        g1=resolve(s,H+a1);g2=resolve(S,H+a1+g1+second)
        fixed.append([sum(a!=b for a,b in zip(middle,g1)),sum(a!=b for a,b in zip(post,g2)),zlib.crc32(post)!=zlib.crc32(g2)])
       if check:check(M,goal,H,s,b,k,e,rows)
       yield (packet,packet2),dict(shift=shift,q=[q1,q2],grid=[k,t,v],drift=[e,delta-e],cut=[i,j],source=l,ref=refs,changed=fixed,absent=new,counts=[A,B],survivors=len(rows))
