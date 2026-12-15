"""Post hoc supplementary controls for all heads unresolved by the original three methods.
The single-gap budget is carried over from A. The group-prefix rule was added after inspection.
Inputs: frozen scan records and original images only. No inventory, inode values or file names.
"""
from blind_d import *
def u(data,i,n=4):return int.from_bytes(data[i:i+n],'little')
def group_prefix(b,bs):
 sb=b[1024:2048];bpg=u(sb,32);ipg=u(sb,40);isz=u(sb,88,2);dsz=max(32,u(sb,254,2))
 check(not(u(sb,96)&(0x10|0x80))and u(sb,20)==0 and dsz==32,'standard 32-bit group descriptors required')
 inode_blocks=(ipg*isz+bs-1)//bs
 def mapping(block):
  group=block//bpg
  pos=bs+dsz*group
  bitmap,imap,it=struct.unpack_from('<III',b,pos)
  if bitmap==block and imap==block+1 and it==block+2:
   return dict(group=group,block_bitmap=bitmap,inode_bitmap=imap,inode_table=it,inode_table_blocks=inode_blocks,resume=it+inode_blocks)
  return None
 return bpg,mapping
def process(b,start,bs,locs):
 z=zlib.decompressobj(31);h=hashlib.sha256();o=hashlib.sha256();total=plain=0;runs=[]
 try:
  for p in locs:
   check(total<CAP and plain<2**31 and p+bs<=len(b),'input bounds')
   buf=b[p:p+bs];raw=z.decompress(buf)
   n=len(buf)-len(z.unused_data);total+=n;plain+=len(raw);h.update(buf[:n]);o.update(raw)
   if runs and sum(runs[-1])==p:runs[-1][1]+=n
   else:runs.append([p,n])
   if z.eof:
    return dict(ok=True,runs=runs,size=total,sha256=h.hexdigest(),output_size=plain,output_sha256=o.hexdigest())
 except (ValueError,zlib.error)as ex:return dict(ok=False,reason=str(ex))
 return dict(ok=False,reason='unterminated')
def skip_groups(b,start,bs):
 bpg,mapping=group_prefix(b,bs);marks=[]
 def locs():
  block=start//bs
  while block*bs<len(b):
   if block*bs!=start and block%bpg==0:
    desc=mapping(block)
    if desc:
     marks.append(desc);block=desc['resume']
   yield block*bs
   block+=1
 return dict(**process(b,start,bs,locs()),metadata=marks)
def single_gap(b,start,bs,limit):
 attempts=offered=0;state=zlib.decompressobj(31)
 for p in range(start,min(len(b),start+65536),bs):
  try:state.decompress(b[p:p+bs])
  except zlib.error:break
  if state.eof:break
  cut=p+bs
  for to in range(cut+bs,min(len(b),cut+limit+1),bs):
   attempts+=1;trial=state.copy()
   try:
    for pos in range(to,min(to+262144,len(b)),bs):
     buf=b[pos:pos+bs];offered+=len(buf);trial.decompress(buf)
     if trial.eof:
      length=pos+len(buf)-len(trial.unused_data)-to
      enc=b[start:cut]+b[to:to+length];dec=zlib.decompress(enc,31)
      return dict(ok=True,attempts=attempts,offered=offered,runs=[[start,cut-start],[to,length]],size=len(enc),sha256=sha(enc),output_size=len(dec),output_sha256=sha(dec))
   except zlib.error:pass
 return dict(ok=False,attempts=attempts,offered=offered)
def extend(folder,name):
 data=(ROOT/(name+'.blind.json.gz')).read_bytes();scan=json.loads(gzip.decompress(data))
 unresolved={p:r for p,r in scan['attempts'].items()if not any(a['ok']for a in r.values())}
 out={}
 with (folder/(name+'.img')).open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as b:
  check(sha(b)==scan['image_sha256'],'image changed')
  bs=scan['block_size']
  for p in unresolved:
   out[p]=dict(group_prefix=skip_groups(b,int(p),bs),single_1MiB=single_gap(b,int(p),bs,1<<20),single_4MiB=single_gap(b,int(p),bs,4<<20))
 print(name,len(unresolved),flush=True)
 return dict(image_sha256=scan['image_sha256'],primary_sha256=sha(data),unresolved=out)
if __name__=='__main__':
 folder=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT.parent/'外部D'
 print(dump(ROOT/'D_posthoc.json',{n:extend(folder,n)for n in NAMES}))
