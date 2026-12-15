"""Independent OpenBSD image reference builder, not a recovery solver.
Python 3.12 + pytsk3==20261210; local install77.img + SHA256 in working dir.
Inputs: https://cdn.openbsd.org/pub/OpenBSD/7.7/i386/ ; no filesystem mounting.
"""
import hashlib, pathlib, re, struct, zlib, json, pytsk3, sys
P=pathlib.Path
def audit(image,manifest):
 arch=json.loads(P(image).with_name('source.json').read_text('utf8'))['arch']
 alias=P(image).name
 code,=re.findall(r'^install(\d{2})\.img$',alias)
 version=code[0]+'.'+code[1]
 h=dict(re.findall(r'^SHA256 \(([^)]+)\) = ([0-9a-f]{64})',P(manifest).read_text(),re.M))
 digest=lambda b:hashlib.sha256(b).hexdigest()
 with open(image,'rb') as fin:
  sha=hashlib.file_digest(fin,'sha256').hexdigest()
  assert sha==h[alias]
  fin.seek(0);mbr=fin.read(512)
  starts=[struct.unpack_from('<I',mbr,446+16*k+8)[0]*512 for k in range(4) if mbr[446+16*k+4]==0xa6]
  off,=starts
  f=pytsk3.FS_Info(pytsk3.Img_Info(image),offset=off)
  unit=f.info.block_size
  assert f.info.ftype==pytsk3.TSK_FS_TYPE_FFS1
  out=dict(url=f'{json.loads(P(image).with_name("source.json").read_text("utf8"))["base"]}',image=image,sha256=sha,bytes=P(image).stat().st_size,fs='FFS1',fragment=unit,partition=off,entries=[])
  for e in f.open_dir(f'/{version}/{arch}'):
   name=e.info.name.name.decode('ascii')
   if not name.endswith('.tgz') and name!='bsd.rd':continue
   n=e.info.meta.size
   at=0;runs=[];ind=[];s=hashlib.sha256();z=zlib.decompressobj(31);o=hashlib.sha256();size=0
   for a in e:
    if a.info.type!=pytsk3.TSK_FS_ATTR_TYPE_DEFAULT:
     ind.extend([off+r.addr*unit,r.len*unit] for r in a if r.addr);continue
    for r in a:
     if at>=n: break
     assert r.addr and at==r.offset*unit
     pos=off+r.addr*unit;count=min(n-at,r.len*unit)
     fin.seek(pos)
     if runs and sum(runs[-1])==pos:runs[-1][1]+=count
     else:runs.append([pos,count])
     while count:
      m=min(count,2**18);b=fin.read(m);assert len(b)==m and b==e.read_random(at,m)
      s.update(b);at+=m;count-=m;v=z.decompress(b);size+=len(v);o.update(v)
   assert at==n and s.hexdigest()==h[name]
   assert z.eof and not z.unused_data and not z.unconsumed_tail
   gaps=[q-p-m for (p,m),(q,_) in zip(runs,runs[1:])]
   rec=dict(name=name,inode=e.info.meta.addr,size=n,runs=runs,indirect=ind,gaps=gaps,sha256=s.hexdigest(),output_size=size,output_sha256=o.hexdigest(),head=e.read_random(0,32).hex(),trailer=e.read_random(n-8,8).hex())
   out['entries'].append(rec)
   print(name,n,size,gaps,rec['head'][:16],flush=True)
 assert {e['name'] for e in out['entries']}=={s for s in h if s.endswith('.tgz') or s=='bsd.rd'}
 q=P(image+'.inventory.json.tmp');q.write_text(json.dumps(out,indent=1));q.replace(image+'.inventory.json')
if __name__=='__main__':audit(*sys.argv[1:])


