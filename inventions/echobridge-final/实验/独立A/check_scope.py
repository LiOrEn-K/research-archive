"""Independently count all eligible gzip and ZIP signatures, including contiguous files.
Enumerates public active files only. Requires the matching pytsk3 build.
"""
from check_references import TARGETS,check,BASE
import collections,hashlib,json,pytsk3,sys
def census(key):
 tag,digest=TARGETS[key]
 d=json.loads((BASE/(tag+'.inventory.json')).read_bytes())
 with (BASE/d['image']).open('rb')as f:
  check(hashlib.file_digest(f,'sha256').hexdigest()==digest,'image digest')
 fs=pytsk3.FS_Info(pytsk3.Img_Info(d['image']),offset=d['partition'])
 folders={'U':['/usr/share','/boot'],'F':['/lib','/usr','/boot','/opt'],'N':['/amd64/binary/sets']}[key]
 counts=collections.Counter();seen=set();fragmented=set()
 def walk(dirent):
  for e in dirent:
   info=e.info
   if not info.meta or not info.name.flags&pytsk3.TSK_FS_NAME_FLAG_ALLOC or not info.meta.flags&pytsk3.TSK_FS_META_FLAG_ALLOC:continue
   inode=info.meta.addr
   if inode in seen or info.name.name in (b'.',b'..'):continue
   seen.add(inode)
   if info.meta.type==pytsk3.TSK_FS_META_TYPE_DIR:
    if key!='N':walk(fs.open_dir(inode=inode))
    continue
   if info.meta.type!=pytsk3.TSK_FS_META_TYPE_REG:continue
   n=info.meta.size
   if (key=='N' and not info.name.name.endswith(b'.tgz')) or (key!='N' and n<=fs.info.block_size):continue
   head=e.read_random(0,4)
   fmt='gzip' if head.startswith(b'\x1f\x8b\x08') else 'zip' if head==b'PK\x03\x04' else None
   if fmt is None:continue
   addresses=[]
   for attr in e:
    if attr.info.type==pytsk3.TSK_FS_ATTR_TYPE_DEFAULT:
     for r in attr:
      addresses.extend(range(r.addr,r.addr+r.len))
   addresses=addresses[:(n+fs.info.block_size-1)//fs.info.block_size]
   check(0 not in addresses and len(addresses)==(n+fs.info.block_size-1)//fs.info.block_size,'sparse')
   count=1+sum(b!=a+1 for a,b in zip(addresses,addresses[1:]))
   counts[fmt+':'+str(count)]+=1
   if count>1:fragmented.add(inode)
 for p in folders:walk(fs.open_dir(p))
 check(fragmented=={r['inode']for r in d['entries']if len(r['runs'])>1},'missed or additional fragmented file')
 print(key,dict(sorted(counts.items())),len(fragmented),flush=True)
 return dict(roots=folders,candidates=sum(counts.values()),format_runs=dict(sorted(counts.items())),fragmented=len(fragmented))
if __name__=='__main__':
 keys=sys.argv[1:]or list(TARGETS)
 rows={k:census(k)for k in keys}
 if keys==list(TARGETS):
  p=BASE/'A_scope.json';b=json.dumps(rows,indent=1).encode('ascii')
  if p.exists():check(p.read_bytes()==b,'census changed')
  else:
   tmp=p.with_suffix('.tmp');tmp.write_bytes(b);tmp.replace(p)
