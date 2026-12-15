"""Independent direct readback, FFS1 block traversal and raw-DEFLATE checks.
Reads public release media only. No mount, no image execution. Python 3.12 stdlib.
"""
from pathlib import Path
import json,hashlib,struct,zlib,collections,sys
BASE=Path(__file__).resolve().parent
TARGETS={
'N':('NetBSD-7.2-amd64','829a6777e62993f54a3de7c434470cc9319e09d85bc2ebdf3556943a9f0f32e2'),
'U':('karmic-server-uec-amd64','c45c5cf2941a6b66f63b3496932321def06c77846fa2b787ce935e432b86c261'),
'F':('Fedora-11-x86_64-Live-KDE','40edf7d886cb2c3c2b6b9a70a3e39ffc99478b29b4af6c33a2431f313a8d0e8a')}
def check(x,detail):
 if not x: raise ValueError(detail)
def read(f,pos,n):
 f.seek(pos); b=f.read(n);check(len(b)==n,'truncated image');return b
def ffs1(f,d,r):
 base=d['partition']
 sb=read(f,base+8192,8192)
 w=struct.unpack_from('<48I',sb)
 unit,frag=w[12:14]
 check(sb[1372:1376]==bytes.fromhex('54190100') and (unit,frag)==(16384,2048) and w[6]==0 and w[29]==unit//4 and w[30]==unit//128,'FFS1 layout')
 group,idx=divmod(r['inode'],w[46])
 inode=read(f,base+(group*w[47]+w[4])*frag+idx*128,128)
 check(struct.unpack_from('<Q',inode,8)[0]==r['size'] and (inode[1]&240)==128,'FFS1 regular file')
 remaining=r['size'];runs=[];tables=[]
 def walk(ptr,dep):
  nonlocal remaining
  if not remaining:return
  check(ptr and ptr<w[9],'missing FFS1 block')
  loc=base+ptr*frag
  if dep:
   tables.append([loc,unit])
   for x in struct.unpack('<4096I',read(f,loc,unit)):
    if not remaining:break
    walk(x,dep-1)
  else:
   n=min(remaining,unit)
   if runs and sum(runs[-1])==loc:runs[-1][1]+=n
   else:runs.append([loc,n])
   remaining-=n
 for i,p in enumerate(struct.unpack_from('<15I',inode,40)):
  walk(p,max(0,i-11))
 check(not remaining and runs==r['runs'],'FFS1 mapping vs reference')
 check(sorted(tables)==sorted(r['indirect']),'FFS1 indirect block list')
def verify_stream(f,r):
 h=hashlib.sha256();h512=hashlib.sha512();o=hashlib.sha256()
 z=zlib.decompressobj(-15);crc=0;total=0;at=0;tr=b''
 for pos,n in r['runs']:
  while n:
   k=min(n,262144);b=read(f,pos,k);n-=k;pos+=k
   h.update(b);h512.update(b)
   if not at:
    check(b[:3]==b'\x1f\x8b\x08' and not b[3]&224,'gzip header')
    flags=b[3];start=10
    if flags&4:start+=2+int.from_bytes(b[start:start+2],'little')
    for bit in [8,16]:
     if flags&bit:start=b.index(0,start)+1
    if flags&2:
     check((zlib.crc32(b[:start])&65535)==int.from_bytes(b[start:start+2],'little'),'header CRC')
     start+=2
    b=b[start:]
   at+=k
   if z.eof:tr+=b
   else:
    out=z.decompress(b);o.update(out);total+=len(out);crc=zlib.crc32(out,crc)
    if z.eof:tr=z.unused_data
   check(len(tr)<=8,'trailing archive data')
 check(z.eof and not z.unconsumed_tail and tr==struct.pack('<II',crc,total&0xffffffff),'DEFLATE/CRC/ISIZE')
 check(at==r['size'] and h.hexdigest()==r['sha256'],'compressed SHA256')
 check('sha512'not in r or h512.hexdigest()==r['sha512'],'compressed SHA512')
 check(total==r['output_size'] and o.hexdigest()==r['output_sha256'],'output SHA256')
 return start
def verify(key):
 tag,expected=TARGETS[key]
 data=json.loads((BASE/(tag+'.inventory.json')).read_bytes())
 check(data['image_sha256']==expected,'unrecognized reference hash')
 rows=[];seen=set();physical=[];meta=[]
 with (BASE/data['image']).open('rb')as f:
  check(hashlib.file_digest(f,'sha256').hexdigest()==expected and f.tell()==data['size'],'image SHA256')
  for r in sorted(data['entries'],key=lambda x:x['runs'][0][0]):
   check(r['inode']not in seen and r['format']=='gzip','duplicate inode or unsupported format');seen.add(r['inode'])
   for i,(pos,n) in enumerate(r['runs']):
    check(pos>=data['partition'] and pos%data['fragment']==0 and n>0 and pos+n<=data['size'],'bounds')
    if i:check(pos!=sum(r['runs'][i-1]),'noncanonical split')
    physical.append((pos,pos+n))
   meta.extend((p,p+n)for p,n in r['indirect'])
   if key=='N':ffs1(f,data,r)
   hdr=verify_stream(f,r)
   if len(r['runs'])==1:continue
   check(all(hdr<=x<r['size']-8 for x in [sum(k for _,k in r['runs'][:j])for j in range(1,len(r['runs']))]),'seam outside DEFLATE payload')
   row=dict(id=key+f'{len(rows)+1:03}',gzip_header_bytes=hdr)
   row.update({k:r[k] for k in ('format','size','sha256','runs','output_size','output_sha256')})
   rows.append(row)
 blocks=sorted(physical+meta)
 check(all(b<=c for(a,b),(c,d)in zip(blocks,blocks[1:])),'data/metadata overlap')
 s=dict(image=data['image'],image_sha256=expected,fs=data['fs'],entries=rows)
 print(key,'files',len(rows),'unique compressed',len({e['sha256']for e in rows}),'seams',sum(len(e['runs'])-1 for e in rows),'segments',dict(collections.Counter(len(e['runs'])for e in rows)),flush=True)
 return s
if __name__=='__main__':
 keys=sys.argv[1:]or list(TARGETS)
 images=[verify(k)for k in keys]
 if keys==list(TARGETS):
  rows=[e for d in images for e in d['entries']]
  print('all',len(rows),'unique compressed',len({e['sha256']for e in rows}),'unique outputs',len({e['output_sha256']for e in rows}),'seams',sum(len(e['runs'])-1 for e in rows))
  payload=json.dumps(images,indent=1).encode('ascii')
  dst=BASE/'A_reference.json'
  if dst.exists():check(dst.read_bytes()==payload,'changed public reference metadata')
  else:
   t=dst.with_suffix('.tmp');t.write_bytes(payload);t.replace(dst)
