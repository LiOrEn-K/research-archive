"""Independent ext3 reference for the public Ubuntu 9.10 UEC image.
No mounting. Validate pytsk3 file content and runs against raw ext3 addresses plus package hashes where present.
"""
import sys,pathlib,struct,hashlib,json,zlib,pytsk3,gzip,io,zipfile,re
P=pathlib.Path
ROOT=P(__file__).resolve().parent
def check(x,why='invariant'):
 if not x:raise ValueError(why)
def run(arch='amd64'):
 tag='karmic-server-uec-'+arch
 src=json.loads((ROOT/(tag+'.source.json')).read_text('utf8'))
 image=ROOT/src['image']
 with image.open('rb')as fin:
  def read(pos,n):
   fin.seek(pos);b=fin.read(n);check(len(b)==n,'physical read');return b
  def u(data,p,n=4):return int.from_bytes(data[p:p+n],'little')
  h=hashlib.file_digest(fin,'sha256').hexdigest()
  check(h==src['image_sha256'])
  fs=pytsk3.FS_Info(pytsk3.Img_Info(image.name))
  sb=read(1024,1024);unit=1024<<u(sb,24)
  check(fs.info.ftype==pytsk3.TSK_FS_TYPE_EXT3 and unit==fs.info.block_size and sb[56:58]==b'\x53\xef')
  gd=(u(sb,20)+1)*unit;inodes=u(sb,40);isz=u(sb,88,2)
  def raw_inode(ino,size):
   group,idx=divmod(ino-1,inodes)
   table=u(read(gd+32*group,32),8)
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
  owners={}
  def live(e):return bool(e.info.name.flags & pytsk3.TSK_FS_NAME_FLAG_ALLOC and e.info.meta and e.info.meta.flags & pytsk3.TSK_FS_META_FLAG_ALLOC)
  for e in fs.open_dir('/var/lib/dpkg/info'):
   if live(e) and e.info.meta.size and e.info.name.name.endswith(b'.md5sums'):
    for line in e.read_random(0,e.info.meta.size).splitlines():
     if len(line)>34:owners['/'+line[34:].decode('utf8','replace')]=line[:32].decode('ascii')
  out=dict(**src,fs='ext3',partition=0,fragment=unit,entries=[],skipped=[])
  seen=set();stack=[('/boot',None),('/usr/share',None)];candidates=0
  while stack:
   path,ino=stack.pop()
   for e in (fs.open_dir(path)if ino is None else fs.open_dir(inode=ino)):
    if not live(e) or e.info.name.name in [b'.',b'..'] or e.info.meta.addr in seen:continue
    seen.add(e.info.meta.addr)
    name=path+'/'+e.info.name.name.decode('utf8','replace')
    if e.info.meta.type==pytsk3.TSK_FS_META_TYPE_DIR:
     stack.append((name,e.info.meta.addr));continue
    if e.info.meta.type!=pytsk3.TSK_FS_META_TYPE_REG or e.info.meta.size<=unit:continue
    pos=e.info.meta.addr;size=e.info.meta.size
    header=e.read_random(0,4)
    if header[:3]!=b'\x1f\x8b\x08' and header!=b'PK\x03\x04':continue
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
    check(runs==runs2,'independent ext3 mapping')
    if len(runs)==1:continue
    contents=b''.join(read(a,b)for a,b in runs)
    check(contents==e.read_random(0,size),'reference content')
    md5=owners.get(name)
    if md5: check(hashlib.md5(contents).hexdigest()==md5,'package content')
    extra={}
    if header[:3]==b'\x1f\x8b\x08':
     z=zlib.decompressobj(31);dec=z.decompress(contents)
     if not z.eof or z.unused_data or z.unconsumed_tail:
      out['skipped'].append(dict(logical_file=name,reason='not single strict gzip stream'));continue
     fmt='gzip';extra=dict(output_sha256=hashlib.sha256(dec).hexdigest(),output_size=len(dec))
    else:
     fmt='zip'
     with zipfile.ZipFile(io.BytesIO(contents))as z:check(z.testzip() is None);extra=dict(members=len(z.filelist))
    row=dict(logical_file=name,name=name.rsplit('/',1)[-1],inode=pos,size=size,sha256=hashlib.sha256(contents).hexdigest(),runs=runs,indirect=ind,format=fmt,gaps=[q-p-n for(p,n),(q,v)in zip(runs,runs[1:])],head=contents[:32].hex(),trailer=contents[-8:].hex(),package_md5=md5,**extra)
    out['entries'].append(row)
    print(name,size,fmt,len(runs),row['gaps'][:10],bool(md5))
  out['candidates']=candidates
  out['scope']='active regular files in /boot and /usr/share; size>4096; gzip/ZIP magic; inode deduplication; fragmented; single gzip members or valid ZIP'
  print('considered',candidates,'fragmented',len(out['entries']),'skipped',len(out['skipped']))
 q=ROOT/(tag+'.inventory.json')
 tmp=q.with_suffix('.json.tmp');tmp.write_text(json.dumps(out,indent=1),'utf8');tmp.replace(q)
if __name__=='__main__':run(*sys.argv[1:])