"""Linux ext2/3/4 reference for the public Linux distribution image.
No mounting. Validate pytsk3 file content and runs against raw ext4 addresses.
"""
import sys,pathlib,struct,hashlib,json,zlib,pytsk3,gzip,io,zipfile,re
P=pathlib.Path
ROOT=P(__file__).resolve().parent
def check(x,why='invariant'):
 if not x:raise ValueError(why)
def run(tag):
 src=json.loads((ROOT/(tag+'.source.json')).read_text('utf8'))
 image=ROOT/src['image']
 with image.open('rb')as fin:
  def read(pos,n):
   fin.seek(pos);b=fin.read(n);check(len(b)==n,'physical read');return b
  def u(data,p,n=4):return int.from_bytes(data[p:p+n],'little')
  h=hashlib.file_digest(fin,'sha256').hexdigest()
  check(h==src['image_sha256'])
  fs=pytsk3.FS_Info(pytsk3.Img_Info(str(image)))
  sb=read(1024,1024);unit=1024<<u(sb,24)
  check(fs.info.ftype in (pytsk3.TSK_FS_TYPE_EXT4,pytsk3.TSK_FS_TYPE_EXT3,pytsk3.TSK_FS_TYPE_EXT2) and unit==fs.info.block_size and sb[56:58]==b'\x53\xef')
  gd=(u(sb,20)+1)*unit;inodes=u(sb,40);isz=u(sb,88,2)
  check(not (u(sb,96)&0x10) and u(sb,254,2) in (0,32,64),'standard descriptors')
  width=64 if u(sb,96)&0x80 else 32
  check(max(32,u(sb,254,2))==width and not u(sb,336),'up to 2^32 blocks')
  check(unit==4096,'require 4096 byte blocks')
  def inode_table(group):
   desc=read(gd+width*group,width);addr=u(desc,8)
   if width==64:check(not u(desc,40),'inode table above 2^32 blocks')
   return addr
  def pointer_inode(ino,size):
   group,idx=divmod(ino-1,inodes)
   table=inode_table(group)
   inode=read(table*unit+idx*isz,isz)
   check(u(inode,4)==size and not u(inode,32)&0x80000,'no extents')
   pointers=struct.unpack_from('<15I',inode,40)
   used=(size+unit-1)//unit;addrs=list(pointers[:min(used,12)]);indirect=[]
   def extend(ptr,depth):
    if len(addrs)>=used:return
    check(ptr>0)
    indirect.append([ptr*unit,unit])
    for x in struct.unpack('<'+str(unit//4)+'I',read(ptr*unit,unit)):
     if len(addrs)>=used:break
     check(x>0,'sparse')
     if depth==1:addrs.append(x)
     else:extend(x,depth-1)
   for k in range(1,4):extend(pointers[11+k],k)
   check(len(addrs)==used==len(set(addrs)) and 0 not in addrs)
   runs=[]
   for i,a in enumerate(addrs):
    length=min(unit,size-i*unit)
    if runs and sum(runs[-1])==a*unit:runs[-1][1]+=length
    else:runs.append([a*unit,length])
   return runs,indirect
  def raw_inode(ino,size):
   group,idx=divmod(ino-1,inodes)
   table=inode_table(group)
   inode=read(table*unit+idx*isz,isz)
   if not u(inode,32)&0x80000:return pointer_inode(ino,size)
   check(u(inode,4)==size and u(inode,108)==0 and u(inode,32)&0x80000,'ext4 extents required')
   def parse(b,depth):
    magic,count,capacity,level,gen=struct.unpack_from('<4HI',b)
    check(0<=depth<6 and depth==level and magic==0xf30a and 0<count<=capacity<=(len(b)-12)//12,'node')
    for k in range(count):
     start,x,y,z=struct.unpack_from('<IHHI',b,12*(k+1))
     check(start==len(addrs),'logical extent order')
     if level==0:
      check(0<x<=32768,'not unwritten')
      initial=(y<<32)|z;check(initial and initial+x<=u(sb,4))
      addrs.extend(range(initial,initial+x))
     else:
      ptr=((z&65535)<<32)|(y<<16)|x
      check(0<ptr<u(sb,4),'child pointer')
      indirect.append([ptr*unit,unit]);parse(read(ptr*unit,unit),depth-1)
   indirect=[];addrs=[];used=(size+unit-1)//unit
   parse(inode[40:100],u(inode,46,2))
   check(len(addrs)==used==len(set(addrs)) and 0 not in addrs)
   runs=[]
   for i,a in enumerate(addrs):
    length=min(unit,size-i*unit)
    if runs and sum(runs[-1])==a*unit:runs[-1][1]+=length
    else:runs.append([a*unit,length])
   return runs,indirect
  def live(e):return bool(e.info.name.flags & pytsk3.TSK_FS_NAME_FLAG_ALLOC and e.info.meta and e.info.meta.flags & pytsk3.TSK_FS_META_FLAG_ALLOC)
  out=dict(**src,fs={pytsk3.TSK_FS_TYPE_EXT4:"ext4",pytsk3.TSK_FS_TYPE_EXT3:"ext3",pytsk3.TSK_FS_TYPE_EXT2:"ext2"}[fs.info.ftype],partition=0,fragment=unit,entries=[],skipped=[])
  seen=set();stack=[('/boot',None),('/usr',None),('/lib',None),('/opt',None)];candidates=0;missing=[]
  while stack:
   path,ino=stack.pop()
   if ino is None:
    try:current=fs.open_dir(path)
    except (OSError,RuntimeError):missing.append(path);continue
   else:current=fs.open_dir(inode=ino)
   for e in current:
    if not live(e) or e.info.name.name in [b'.',b'..'] or e.info.meta.addr in seen:continue
    seen.add(e.info.meta.addr)
    name=path+'/'+e.info.name.name.decode('utf8','replace')
    if e.info.meta.type==pytsk3.TSK_FS_META_TYPE_DIR:
     stack.append((name,e.info.meta.addr));continue
    if e.info.meta.type!=pytsk3.TSK_FS_META_TYPE_REG or e.info.meta.size<=unit:continue
    pos=e.info.meta.addr;size=e.info.meta.size
    header=e.read_random(0,4)
    if header[:3]!=b'\x1f\x8b\x08':continue
    candidates+=1
    runs,ind=raw_inode(pos,size);logical=0;runs2=[]
    for att in e:
     if att.info.type!=pytsk3.TSK_FS_ATTR_TYPE_DEFAULT:continue
     for r in att:
      if logical>=size:break
      check(r.addr and logical==r.offset*unit,'address')
      loc=r.addr*unit;cnt=min(r.len*unit,size-logical)
      if runs2 and sum(runs2[-1])==loc:runs2[-1][1]+=cnt
      else:runs2.append([loc,cnt])
      logical+=cnt
    check(runs==runs2,'independent ext4 mapping')
    if len(runs)==1:continue
    contents=b''.join(read(a,b)for a,b in runs)
    check(contents==e.read_random(0,size),'reference content')
    extra={}
    if header[:3]==b'\x1f\x8b\x08':
     z=zlib.decompressobj(31)
     try:dec=z.decompress(contents)
     except zlib.error:out['skipped'].append(dict(logical_file=name,reason='gzip error'));continue
     if not z.eof or z.unused_data or z.unconsumed_tail:
      out['skipped'].append(dict(logical_file=name,reason='not single strict gzip stream'));continue
     fmt='gzip';extra=dict(output_sha256=hashlib.sha256(dec).hexdigest(),output_size=len(dec))
    row=dict(logical_file=name,name=name.rsplit('/',1)[-1],inode=pos,size=size,sha256=hashlib.sha256(contents).hexdigest(),runs=runs,indirect=ind,format=fmt,gaps=[q-p-n for(p,n),(q,v)in zip(runs,runs[1:])],head=contents[:32].hex(),trailer=contents[-8:].hex(),**extra)
    out['entries'].append(row)
    print(name,size,fmt,len(runs),row['gaps'][:10])
  out['candidates']=candidates;out['missing_roots']=missing
  out['scope']='active regular files in /boot, /usr, /lib, /opt; size>4096; gzip magic; inode deduplication; fragmented; single gzip members'
  print('considered',candidates,'fragmented',len(out['entries']),'skipped',len(out['skipped']))
 q=ROOT/(tag+'.inventory.json')
 tmp=q.with_suffix('.json.tmp');tmp.write_text(json.dumps(out,indent=1),'utf8');
 if q.exists():check(q.read_bytes()==tmp.read_bytes(),'inventory changed');tmp.unlink()
 else:tmp.replace(q)
if __name__=='__main__':run(*sys.argv[1:])