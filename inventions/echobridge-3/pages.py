"""Read-only ZIP carver over a raw image or a sorted pool of 4 KiB pages. No allocation records."""
import hashlib,struct,zlib,json,collections,zipfile,re,io,sys,mmap,time
from pathlib import Path
H=lambda b:hashlib.sha256(b).hexdigest()
G=4096
LOC=b'PK\x03\x04';CEN=b'PK\x01\x02';EO=b'PK\x05\x06'
def need(x,why):
 if not x: raise ValueError(why)
def u(f,d,p):return struct.unpack_from('<'+f,d,p)
class Pool:
 def __init__(self,path):
  self.f=open(path,'rb'); self.d=mmap.mmap(self.f.fileno(),0,access=mmap.ACCESS_READ)
  self.order=None
  if self.d[:8]==b'ECHOPG03':
   k=u('I',self.d,8)[0];need(12+8*k+k*G==len(self.d) and k<300000,'page count')
   self.order=list(u(str(k)+'Q',self.d,12));self.index={x:i for i,x in enumerate(self.order)}
   need(len(self.index)==k and self.order==sorted(self.order),'page order');self.first=12+8*k
 def close(self):self.d.close();self.f.close()
 def hits(self,tag):
  i=self.first if self.order else 0
  while True:
   i=self.d.find(tag,i)
   if i<0:return
   if self.order:
    k,r=divmod(i-self.first,G)
    yield self.order[k]*G+r
   else:yield i
   i+=1
 def read(self,p,n):
  if p<0 or n<0:return b''
  if not self.order:return self.d[p:p+n]
  i,r=divmod(p,G);ix=self.index.get(i)
  if ix is None:return b''
  j=ix+(r+n-1)//G
  if j>=len(self.order) or self.order[j]-i!=j-ix:return b''
  a=self.first+ix*G+r
  return self.d[a:a+n]
 def raw(self,p):
  if self.order:return self.first+self.index[p//G]*G+p%G
  return p
def norm(k):
 return k[:10]+bytes(12)+k[22:] if k[2]&8 else k
def build(pool):
 idx=collections.defaultdict(list)
 for i,p in enumerate(pool.hits(LOC)):
  need(i<250000,'header count')
  h=pool.read(p,30)
  if len(h)!=30:continue
  f,x=u('HH',h,26)
  if 0<f<=2048:
   key=h[4:28]+pool.read(p+30,f)
   idx[norm(key)].append((p,x))
 return idx
def directory(pool,idx,e,owned=()):
 d=pool.read(e,22);disk,disk2,k,n,l,o,c=u('4H2IH',d,4)
 need(disk==disk2==0 and k==n and 0<n<=20000 and 0<l<=4000000 and 0<o<=90000000 and (e-l-o)%G==0,'unsupported footer')
 cd=pool.read(e-l,l+22+c);need(len(cd)==l+22+c,'split directory')
 rows=[];q=0;out=0
 for _ in range(n):
  need(cd[q:q+4]==CEN,'directory signature')
  f,x,b=u('HHH',cd,q+28);flag,method=u('HH',cd,q+8);crc,C,N=u('III',cd,q+16);s=u('I',cd,q+42)[0];out+=N
  need(0<f<=2048 and not flag&0x2041 and method in (0,8) and N<64000000 and C<24000000 and out<300000000,'unsupported member')
  key=cd[q+6:q+28]+cd[q+28:q+30]+cd[q+46:q+46+f]
  opts=[(p,ex) for p,ex in idx.get(norm(key),[]) if (p-s)%G==0]
  if not opts and rows and len(rows[-1][1])==1 and (s%G)+30+f>G:
   last=rows[-1];q0=last[1][0][0]+s-last[0]
   if pool.read(q0,4)==LOC:opts=[(q0,None)]
  need(opts,'unanchored header')
  rows.append((s,opts,30+f,method,C,N,crc,len(opts),flag))
  q+=46+f+x+b
 need(q==l,'directory length')
 rows.sort()
 need(rows[0][0]==0,'missing start')
 out=[(o,e-l)]
 for s,opts,h,me,C,N,crc,num,flag in rows[::-1]:
  t,b=out[-1][:2]
  p,ex=min(opts,key=lambda opt:(opt[0] in owned,abs((opt[0]-s)-(b-t))))
  if ex is None:
   need(not flag&8,'split local descriptor');ex=t-s-C-h;need(0<=ex<=65535,'extra field')
  out.append((s,p,h+ex,me,C,N,crc,num,flag))
 return out[::-1],cd
def check(v,method,N,crc):
 if method==8:
  z=zlib.decompressobj(-15)
  try:b=z.decompress(v,N+1)
  except zlib.error:return False
  if not z.eof or z.unused_data or z.unconsumed_tail:return False
 else:b=v
 return len(b)==N and zlib.crc32(b)==crc
def segment(pool,p,m,h,method,C,N,crc,diff,mode,extra=None):
 # Enumerate every one-seam split of this member, given its two anchors.
 choices={}
 def take(v,a):
  if len(v)==m and v[:4]==LOC and check(v[h:],method,N,crc):
   choices.setdefault(v,[]).append(a)
 if diff==0:take(pool.read(p,m),None)
 else:
  if mode=='direct':raise ValueError('offset changed')
  for a in range((-p)%G or G,m+1,G):
   if a<4:continue
   if a<m and diff<0 and diff+m>0:continue
   v=pool.read(p,a)
   if len(v)==a:take(v+pool.read(p+diff+a,m-a),a)
 if not choices and extra and method==8:
  for v,path in extra(pool,p,m,h,C,N,crc,diff):take(v,path)
 need(len(choices)==1,'no match' if not choices else 'ambiguous bytes')
 return next(iter(choices.items()))
def scan(pool,mode='split',extra=None,verbose=False,on_ok=None,idx=None,owned=(),omit=()):
 if idx is None:idx=build(pool)
 records=[]
 for i,e in enumerate(pool.hits(EO)):
  need(i<20000,'directory count')
  if e in omit:continue
  r=dict(footer=e,changes=0,adjusted=[],dup_keys=0);records.append(r)
  try:
   a,cd=directory(pool,idx,e,owned);r.update(start=a[0][1],n=len(a)-1)
   data=bytearray();runs=[]
   def extend(pos,n):
    if n<=0:return
    if runs and runs[-1][0]+runs[-1][1]==pos:runs[-1][1]+=n
    else:runs.append([pos,n])
   for row,(t,b,*_) in zip(a,a[1:]):
    s,p,h,me,C,N,crc,cnt,flag=row;diff=(b-t)-(p-s);r['dup_keys']+=cnt>1
    d=t-s-h-C
    need(d in ((12,16) if flag&8 else (0,)),'unhandled trailer or offset')
    trail=pool.read(b-d,d)
    if d:
     need(trail==(b'PK\x07\x08' if d==16 else b'')+struct.pack('<III',crc,C,N),'descriptor')
     need(all(x in (0,y) for x,y in zip(u('III',pool.read(p,26),14),(crc,C,N))),'bad header')
    if diff:
     r['changes']+=1;r['at']=[s,p,h,me,C,N,crc,diff]
    v,locations=segment(pool,p,t-s-d,h,me,C,N,crc,diff,mode,extra)
    if diff or locations!=[None]:r['adjusted'].append([s,locations])
    loc=locations[0]
    if loc is None:extend(p,len(v))
    elif isinstance(loc,int):extend(p,loc);extend(p+diff+loc,len(v)-loc)
    else:
     for lft,rgt in loc:extend(lft,rgt-lft)
    extend(b-d,d)
    if not flag&8:need(u('III',v,14)==(crc,C,N),'header fields')
    need(30+sum(u('HH',v,26))==h,'header size')
    data.extend(v);data.extend(trail)
   data.extend(cd);extend(a[-1][1],len(cd))
   need(all(j+n<=k for (j,n),(k,_) in zip(sorted(runs),sorted(runs)[1:])),'overlap')
   need(sum(n for j,n in runs)==len(data) and all(pool.read(j,n)==data[t:t+n] for (j,n),t in zip(runs,__import__('itertools').accumulate([0]+[n for j,n in runs]))),'readback')
   with zipfile.ZipFile(io.BytesIO(data)) as z:need(len(z.filelist)==len(a)-1 and z.testzip() is None,'final check')
   r.update(sha=H(data),size=len(data),runs=runs);r.pop('at',None)
   if on_ok:on_ok(r,data)
  except (ValueError,KeyError,struct.error,zipfile.BadZipFile,NotImplementedError,RuntimeError,EOFError,UnicodeError,zlib.error) as ex:
   r['error']=str(ex)
  if verbose:print(r.get('start'),r.get('sha','')[:9],r.get('error',''),r.get('at',''),flush=True)
 return records
def staged(pool,mode,extra,verbose=False,emit=None):
 idx=build(pool)
 direct=scan(pool,'direct',None,False,emit,idx)
 if mode=='direct':return direct
 done=[x for x in direct if 'sha' in x];skip={x['footer'] for x in done}
 locked={x for x in (p for vals in idx.values()for p,_ in vals) if any(r['start']<=x<r['start']+r['size'] for r in done)}
 rest=scan(pool,mode,extra,verbose,emit,idx,locked,skip)
 if locked:
  # Recover an alternative if a complete archive also provides plausible local records.
  alt=scan(pool,mode,None,False,None,idx,(),skip)
  others={r['footer']:r for r in alt if 'sha' in r}
  for i,r in enumerate(rest):
   b=others.get(r['footer'])
   if not b:continue
   if 'sha' not in r:
    b['fallback']='anchors shared';rest[i]=b
   elif r['runs']!=b['runs']:r['alternative']=b
 if pool.order and mode=='pool':
  free=set(pool.order)
  good=done+[x for x in rest if 'sha' in x]
  for rec in good:
   for p,n in rec['runs']:free.difference_update(range(p//G,(p+n-1)//G+1))
  islands=[]
  for x in sorted(free):
   if not islands or islands[-1][1]!=x*G:islands.append([x*G,x*G+G])
   else:islands[-1][1]+=G
  def bridge(pool,p,m,h,C,N,crc,diff):
   import itertools
   end=p+m+diff
   first=next((b for a,b in islands if a<=p<b),None)
   last=next((a for a,b in islands if a<end<=b),None)
   if first is None or last is None or first==last:return
   mid=[(a,b)for a,b in islands if b!=first and a!=last]
   need(len(mid)<=16,'pool budget')
   for k in range(1,min(4,len(mid))+1):
    for comb in itertools.permutations(mid,k):
     runs=[(p,first),*comb,(last,end)]
     if sum(b-a for a,b in runs)==m:yield b''.join(pool.read(a,b-a)for a,b in runs),runs
  again=scan(pool,mode,bridge,verbose,emit,idx,locked,{r['footer'] for r in good})
  return good+again
 return done+rest
if __name__=='__main__':
 p=Pool(sys.argv[1])
 res=scan(p,verbose=True);p.close()
 Path(sys.argv[2]).write_text(json.dumps(res,indent=1),'utf8')
