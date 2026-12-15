"""Generate intact reference extents from a verified NetBSD release image; no recovery code is used.
Requires Python 3.12 + pytsk3; provide netbsd_fetch.py outputs.
"""
import sys,struct,hashlib,json,zlib,pytsk3,pathlib
P=pathlib.Path
ROOT=P(__file__).resolve().parent
def check(x,why='invariant'):
 if not x:raise ValueError(why)
def run(tag):
 meta=json.loads((ROOT/(tag+'.source.json')).read_text('utf8'))
 image=ROOT/meta['image']
 arch=tag.split('-')[-1]
 with image.open('rb')as f:
  image_sha=hashlib.file_digest(f,'sha256').hexdigest()
  check(image_sha==meta['image_sha256'],'image digest')
  f.seek(0);mbr=f.read(512)
  starts=[struct.unpack_from('<I',mbr,446+16*k+8)[0]*512 for k in range(4) if mbr[446+16*k+4]==0xa9]
  off,=starts
  fs=pytsk3.FS_Info(pytsk3.Img_Info(image.name),offset=off)
  check(fs.info.ftype in (pytsk3.TSK_FS_TYPE_FFS1,pytsk3.TSK_FS_TYPE_FFS2))
  unit=fs.info.block_size
  folder='/'+arch+'/binary/sets/'
  obj={k:v for k,v in meta.items()if k!='member_hashes'}
  obj.update(fs='FFS1' if fs.info.ftype==pytsk3.TSK_FS_TYPE_FFS1 else 'FFS2',partition=off,fragment=unit,entries=[])
  members=meta['member_hashes']
  for e in fs.open_dir(folder):
   name=e.info.name.name.decode('ascii')
   if not name.endswith('.tgz'):continue
   size=e.info.meta.size
   s=hashlib.sha256();official=hashlib.sha512();o=hashlib.sha256()
   z=zlib.decompressobj(31);outlen=0
   logical=0;ind=[];runs=[]
   for attr in e:
    if attr.info.type!=pytsk3.TSK_FS_ATTR_TYPE_DEFAULT:
     ind.extend([off+r.addr*unit,r.len*unit]for r in attr if r.addr);continue
    for r in attr:
     if logical>=size:break
     check(r.addr and logical==r.offset*unit,'address')
     start=off+r.addr*unit;count=min(size-logical,r.len*unit)
     if runs and sum(runs[-1])==start:runs[-1][1]+=count
     else:runs.append([start,count])
     f.seek(start)
     while count:
      chunk=min(count,262144);b=f.read(chunk)
      check(len(b)==chunk and b==e.read_random(logical,chunk),'inode readback')
      s.update(b);official.update(b);logical+=chunk;count-=chunk
      out=z.decompress(b);outlen+=len(out);o.update(out)
   check(logical==size and z.eof and not z.unused_data and not z.unconsumed_tail,'single gzip member')
   check(official.hexdigest()==members[name],'official set sha512')
   check(all(p+m<=q for (p,m),(q,n)in zip(sorted(runs),sorted(runs)[1:])))
   gaps=[q-p-m for (p,m),(q,_)in zip(runs,runs[1:])]
   row=dict(logical_file=folder+name,name=name,sha256=s.hexdigest(),size=size,sha512=official.hexdigest(),inode=e.info.meta.addr,runs=runs,gaps=gaps,indirect=ind,format='gzip',output_size=outlen,output_sha256=o.hexdigest(),head=e.read_random(0,32).hex(),trailer=e.read_random(size-8,8).hex())
   obj['entries'].append(row)
   print(name,size,gaps,flush=True)
  check(set(r['name']for r in obj['entries'])=={k for k in members if k.endswith('.tgz')})
 out=ROOT/(tag+'.inventory.json')
 tmp=out.with_suffix('.json.tmp');tmp.write_text(json.dumps(obj,indent=1),'utf8');tmp.replace(out)
 print(len(obj['entries']),sum(len(e['runs'])>1 for e in obj['entries']),flush=True)
 return obj
if __name__=='__main__':run(*sys.argv[1:])