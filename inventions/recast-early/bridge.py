from graft import *
import ctypes as ct,collections
I=ct.c_int;S=ct.c_char_p;U=ct.c_uint32;V=ct.c_int64
lib=ct.CDLL(str(Path(__file__).resolve().with_suffix('.dll')))
lib.project.argtypes=[S,I,U,S,I,I,I,S,S,ct.POINTER(I),I,I,U,I,ct.POINTER(I),I,ct.POINTER(V)]
def project(history,c0,after,extra,h,tokens,n,crc,debt):
 seq=(I*(len(tokens)*3))(*(v for t in tokens for v in t))
 lit=bytes(h[0].enc.get(j,(0,0))[1]for j in range(288))
 dis=bytes(h[1].enc.get(j,(0,0))[1]for j in range(32))
 cap=512
 ans=(I*(cap*2))();met=(V*12)()
 count=lib.project(history,len(history),c0,after[:-8],len(after)-8,extra,int(h[2]),lit,dis,seq,len(tokens),n,crc,debt,ans,cap,met)
 if count==-2:return None,list(met)
 if count<0:raise RuntimeError('projection error')
 return sorted(tuple(ans[2*i:2*i+2]) for i in range(count)),list(met)
def match(before,after,width,don,ctx,record,mode='cut',witness=None):
 # At each outside read prefer the nearest available old word. Preserve interior copying.
 if ctx is None:return
 p,init,h,m=ctx
 keep=len(before)*8-p;goal=keep+width*8
 lv=int.from_bytes(before[p//8:],'little')>>(p%8);rv=int.from_bytes(after[:8],'little')
 crc,entire=struct.unpack('<II',after[-8:])
 if not(m<entire<=MAX)or len(after)<=8:return
 c0=None;flags=record.setdefault('metrics',collections.Counter())
 for ix in don.anchors(init):
  begin=don.starts[ix];symbols=[];active=[];schedule={0}
  prev=bytearray(init);omitted=0;blind=0;left=True;changes=0
  for j in range(ix,min(len(don.t),ix+width*8+1)):
   t=don.t[j];sym,n,d=t;pos=don.starts[j];r=pos-begin;fresh=False
   if d and d>r:
    word=don.data[pos:pos+n]
    near=nearest(prev,word)
    if near:
     changes+=near!=d;t=(sym,n,near)
    else:
     if mode=='fallback':pass
     elif mode=='context':
      # Strong comparison: prefer a long matching context even when the word has changed.
      for span in (64,48,32,16,12,8,4):
       src=pos-d
       if src<span:continue
       pre=don.data[src-span:src]
       i=prev.rfind(pre, max(0,len(prev)-32768-span),len(prev)-1)
       if i>=0:
        new=len(prev)-i-span
        if new>0 and new<=32768:
         t=(sym,n,new);break
     else:
      fresh=True;t=(sym,n,-1)
   if mode=='mapped'and d and d<=r:
    t=(sym,n,d)
   try:
    if fresh:
     if len(active)>=2 or omitted<keep or r+n>32768:break
     # Length symbol is part of the constant bit budget.
     b,k=h[0].enc[sym];k+=X[sym-257]
     off=r+n
     wd={h[1].enc[a][1]+Y[a]for a in range(30)if a in h[1].enc and D[a]<=len(init)+r and D[a+1]>off}
     schedule={z+w for z in schedule for w in wd}
     if not schedule:break
     active.append(len(symbols));flags['root']+=1
    else:b,k=pack(t,h)
   except KeyError:break
   if omitted<keep and (b&((1<<min(k,keep-omitted))-1))!=((lv>>omitted)&((1<<min(k,keep-omitted))-1)):break
   symbols.append(t);omitted+=k
   prev+=don.data[pos:pos+n]
   if omitted+max(schedule)<goal:continue
   for debt in sorted(schedule):
    extra=omitted+debt-goal
    if extra<0 or extra>=k or fresh:continue
    if extra and b>>(k-extra)!=rv&((1<<extra)-1):continue
    if not active:
     if mode not in ['fallback','context','cut']:continue
     answers=[(0,0)];met=[]
    else:
     if c0 is None:
      g=zlib.decompressobj(31);data=g.decompress(before,MAX+1)
      if len(data)!=m or not data.endswith(init):return
      c0=zlib.crc32(data)
     flags['landing']+=1
     answers,met=project(init,c0,after,extra,h,symbols,entire-m,crc,debt)
     if met[0]:
      for key,v in zip(['valid','roots','touch','propagated','choices','indexed','splits','survivors'],met):flags[key]+=v
      if witness is not None:witness(dict(tokens=symbols.copy(),debt=debt,extra=extra,met=met,answers=answers,at=active.copy(),start=p))
     if answers is None:
      flags['overflow']+=1;continue
    for distances in answers:
     sol=symbols.copy()
     for a,idx in enumerate(active):sol[idx]=(*sol[idx][:2],distances[a])
     value=bits=0
     for st in sol:
      z,count=pack(st,h);value|=z<<bits;bits+=count
     must(bits==goal+extra and value&((1<<keep)-1)==lv and (value>>goal)==rv&((1<<extra)-1))
     patch=((value>>keep)&((1<<(width*8))-1)).to_bytes(width,'little')
     try:plain(before+patch+after)
     except (ValueError,zlib.error):
      if active:raise RuntimeError('projection gave a non-member')
      continue
     record['claims'].setdefault(patch,[]).append((mode,begin,changes,extra,keep,len(sol),distances,met))
   schedule={z for z in schedule if omitted+z<goal}
   if not schedule:break
def solve(before,after,width,don,ctx,modes=('native','relocate','recent','fallback','context','cut'),witness=None):
 record=recover(before,after,width,don,ctx,[m for m in modes if m in ('native','relocate','recent')])
 for m in modes:
  if m in ('fallback','context','cut'):match(before,after,width,don,ctx,record,m,witness)
 return record
def repair(before,after,don,width=512,**kw):
 return solve(before,after,width,don,next(contexts(before,[len(before)]))[1],**kw)
