"""Recover candidate dictionaries without relying on the final CRC or ISIZE.
Run with a fresh working directory per disk. Private full windows are not distributed."""
from seek import *
import concurrent.futures as futures,struct,subprocess,shutil
R=32784
DLL=ct.CDLL(str(P/'trace17.dll'));B=ct.c_char_p;U=ct.c_uint32
DLL.record.argtypes=[B,A,B,A,A,I,I,I,ct.POINTER(I),ct.c_wchar_p]
DLL.track.argtypes=[B,A,A,ct.POINTER(I),ct.POINTER(A),A]
DLL.stock17.argtypes=[B,A,A,B,A,A,ct.POINTER(U)]
def find(d,idx):
 dyn=sorted({int(v[0])for row in open(idx,'rb')if(v:=row.split())[-1]==b'2'})
 follow=set();stat=(I*3)();at=(A*32768)();z=[]
 for a in dyn:
  if a in follow:continue
  start=a//8
  for size in (1<<20,1<<26):
   raw=d[start:start+size];k=DLL.track(raw,len(raw),a%8,stat,at,len(at))
   assert k>=0
   if stat[0]or stat[2]<len(raw)or len(raw)<size:break
  follow.update(start*8+v for v in at[:k])
  if not stat[0]:continue
  end=start+stat[0]+8
  if end>len(d)or end-start<65536 or k<2 or not(0<stat[1]<=268435456):continue
  z.append(dict(a=a,end=end,out=stat[1],blocks=k+1))
 return z
def stock(segment,phase,n,rows,path,threads):
 cnt=32
 def step(i):
  with path.open('rb')as f:
   f.seek(i*R);raw=f.read(min(cnt,rows-i)*R)
  k=len(raw)//R
  v=(U*k)()
  code=DLL.stock17(segment,len(segment),phase,raw,k,n,v)
  if code:raise RuntimeError((path,i,code))
  return bytes(v)
 out=path.with_suffix('.crc');tmp=path.with_suffix('.progress')
 if out.exists():
  assert out.stat().st_size==rows*4
  return out.read_bytes()
 assert (not tmp.exists())or tmp.stat().st_size%(cnt*4)==0 or tmp.stat().st_size==rows*4
 start=tmp.stat().st_size//4 if tmp.exists()else 0
 with tmp.open('ab')as f,futures.ThreadPoolExecutor(max_workers=threads)as work:
  for j,data in enumerate(work.map(step,range(start,rows,cnt))):
   f.write(data)
   if (j+1)%64==0:
    f.flush();print(path.stem,f.tell()//4,rows,flush=True)
 assert tmp.stat().st_size==rows*4
 tmp.replace(out);return out.read_bytes()
def run(img,src,idx,temp,dst,threads,workers):
 temp.mkdir(exist_ok=True,parents=True)
 if not idx.exists():
  with idx.with_suffix('.creating').open('xb')as f:subprocess.run([str(P.parent/'chain.exe'),img.name],cwd=img.parent,stdout=f,check=True)
  idx.with_suffix('.creating').replace(idx)
 q=json.loads(src.read_text());assert q['failed']==len(q['cases'])and all(r['same']for r in q['cases'])
 heads=[r['pos']for r in q['cases']if not r['runs'][0]['hits']]
 with img.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as d:
  assert H(d)==q['sha256']
  tails=find(d,idx);print(img.name,len(heads),len(tails),flush=True)
  s=dict(image=img.name,sha=q['sha256'],heads=heads,tails=tails,trace_dll=H((P/'trace17.dll').read_bytes()),src=H(src.read_bytes()),index=H(idx.read_bytes()))
  import threading
  from concurrent.futures import ThreadPoolExecutor,as_completed
  lock=threading.Lock()
  total=len(heads)*len(tails)
  completed={}
  if dst.exists():
   prior=json.loads(dst.read_text());records=prior.pop('rows')
   assert s==prior
   for i,row in enumerate(records):
    if row is not None:completed[i]=row
  def process(i,p,a0):
   pos=a0['a'];b=(pos+7)//8;origin=max(0,((b+4095)//4096)*4096-65536)
   stem=str(i);tr=temp/(stem+'.trace')
   if i not in completed:
    assert not tr.exists()
    assert shutil.disk_usage(temp).free>15*1024**3
    buf=d[p:p+67108864];sl=d[origin:b];st=(I*9)()
    t=time.monotonic();k=DLL.record(buf,len(buf),sl,len(sl),pos-origin*8,p,origin,a0['end'],st,str(tr.absolute()))
    elapsed=time.monotonic()-t
    assert k>=0 and k==st[3]-st[2]and tr.stat().st_size==k*R
    with tr.open('rb')as g:sha=hashlib.file_digest(g,'sha256').hexdigest()
    row=dict(pos=p,origin=origin,idx=i%len(tails),seconds=elapsed,k=k,counts=list(st),sha=sha)
   else:
    row=completed[i].copy()
   k=row['k']
   if not k or 'stock'in row:return row
   assert row['pos']==p and row['origin']==origin
   with tr.open('rb')as g:assert hashlib.file_digest(g,'sha256').hexdigest()==row['sha']
   raw=d[pos//8:a0['end']-8]
   print(i,p,k,len(raw),a0['out'],round(row['seconds'],3),flush=True)
   with lock:
    t=time.monotonic();vec=stock(raw,pos%8,a0['out'],k,tr,threads)
   # Record the complete vector before consulting either footer field.
   row['stock']=H(vec);row['threads']=threads;row['last_s']=time.monotonic()-t
   crc,isize=struct.unpack_from('<II',d,a0['end']-8)
   kept=[];n_equal=0
   with tr.open('rb')as g,mmap.mmap(g.fileno(),0,access=mmap.ACCESS_READ)as events:
    for j,(v,)in enumerate(struct.iter_unpack('<I',vec)):
     cut,off,prior,c=struct.unpack_from('<4I',events,j*R)
     n_equal+=prior+a0['out']==isize
     if v==crc:
      packed=d[p:p+cut]+d[origin+off:a0['end']]
      # Raw member without its trailer: also check the prefix, alignment and CRC.
      o=zlib.decompress(packed[10:-8],-15)if packed[3]==0 else None
      if o is not None:assert zlib.crc32(o)==v and len(o)==prior+a0['out']
      good=False
      try:
       z=zlib.decompressobj(31);m=z.decompress(packed)
       good=z.eof and not z.unused_data and len(m)==prior+a0['out']
      except zlib.error:pass
      kept.append(dict(cut=cut,jump=origin+off-p-cut,size=len(packed),sha256=H(packed),output_size=len(m)if good else None,output_sha256=H(m)if good else None,full=good))
   row.update(crc_hits=kept,size_hits=n_equal)
   print('verified',len(kept),n_equal,flush=True)
   return row

  def commit():
   for attempt in range(31):
    try:
     save(dst,dict(s,rows=[completed.get(j)for j in range(total)]));break
    except PermissionError:
     if attempt>=30:raise
     time.sleep(.2)
  with ThreadPoolExecutor(max_workers=workers)as group:
   jobs={}
   for i,(p0,a0)in reversed(list(enumerate(itertools.product(heads,tails)))):
    if i in completed and (not completed[i]['k'] or 'stock'in completed[i]):continue
    jobs[group.submit(process,i,p0,a0)]=i
   for job in as_completed(jobs):
    completed[jobs[job]]=job.result()
    commit()
    if len(completed)%10==0:print('complete',len(completed),'of',total,flush=True)
  assert len(completed)==total
  commit()
if __name__=='__main__':
 if not __debug__:raise SystemExit('Run without -O')
 run(*map(Path,sys.argv[1:6]),int(sys.argv[6]),int(sys.argv[7]))
