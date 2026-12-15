from endpoint import *
def dual(before,mid,after,d,st,allow=(1,2,3,4,5,6)):
 if not 512<=len(mid)<=4096 or len(after)<9 or len(before)<10:return
 ctx=next(contexts(before,[len(before)]))[1]
 if not ctx:return
 p,H,h,m=ctx;locs=anchor(H,d)
 if not locs:return
 l=locs[0]
 plainpre=zlib.decompressobj(31).decompress(before,MAX+1)
 if len(plainpre)!=m:return
 cr=zlib.crc32(plainpre);groups=collections.defaultdict(list);wanted=int.from_bytes(after[-8:-4],"little");prefixes={};tails={}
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
     count=int.from_bytes(after[-4:],'little')-m-N
     if not 0<count<=4194304:continue
     if q1 not in prefixes:
      try:head1,last=handler(before,ctx,mid,q1,a)
      except (ValueError,EOFError,IndexError,struct.error):
       st['header_failure']+=1;continue
      prefixes[q1]=prepare(mid,q1,head1),last
     ms,last=prefixes[q1]
     key=q2,last
     if key not in tails:tails[key]=prepare(after[:-8],q2,last)
     go=engine(H,ms,tails[key],t,count)
     b=d[l:end]+bytes(t)+d[nxt:R]
     for e in allow:
      if delta-e not in allow:continue
      k=end-l-e;u=k+t;v=N-u
      if not(96<=k<=8192 and 96<=v<=8192)or s.min()< -k-len(H):continue
      if st['joins']>=45000:return
      B=b[e:k+e]+b[u+delta:]
      C=b[:k]+b[u+e:u+e+v]
      st['joins']+=1
      try:base,V,info=oriented(go,B,C,k,cr)
      except (ValueError,zlib.error):
       st['decode_reject']+=1;continue
      rows=matches(B,C,k,wanted,base,V)
      st.update(crc_pairs=len(rows),fallback=int(info['fallback']),reroute=int(info.get('reroute',0)>0))
      for i,j in rows:
       first=b[:i]+b[i+e:k+e];second=b[u+e:u+e+j]+b[u+delta+j:]
       assert len(first)==k and len(second)==v
       mark=q1,q2,first,second
       if mark in seen:continue
       seen.add(mark)
       if len(seen)>128:return
       actual=go(first,second)
       middle=actual[k:u];data=actual[:N];post=actual[N:]
       must(zlib.crc32(post,zlib.crc32(data,cr))==int.from_bytes(after[-8:-4],'little'))
       packet=getpatch(before,ctx,first,(middle+second)[:320],q1,mid)
       if packet is None:continue
       before2=before+packet+mid
       newctx=(len(before2)*8-a,(H+first+middle)[-32768:],tab,m+u)
       packet2=getpatch(before2,newctx,second,post[:320],q2,after)
       if packet2 is None:continue
       try:must(plain(before2+packet2+after)==plainpre+data+post)
       except (ValueError,zlib.error):continue
       yield (packet,packet2),dict(q=[q1,q2],grid=[k,t,v],shift=shift,source=l,drift=[e,delta-e],cut=[i,j],orientation=info)
