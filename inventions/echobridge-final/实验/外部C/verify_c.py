"""Verify frozen reference files and raw extents; do not use as a recovery algorithm."""
from pathlib import Path
from hashlib import sha256,file_digest
import json,zlib,gzip,zipfile,io,sys
root=Path(__file__).resolve().parent
def check(test,msg):
 if not test:raise ValueError(msg)
def verify(r,data):
 check(len(data)==r['size'] and sha256(data).hexdigest()==r['sha256'],'compressed length/hash')
 if r['format']=='gzip':
  z=zlib.decompressobj(31);out=z.decompress(data)
  check(z.eof and not z.unused_data and not z.unconsumed_tail,'single member')
  check(gzip.decompress(data)==out,'gzip APIs')
  check(len(out)==r['output_size'] and sha256(out).hexdigest()==r['output_sha256'],'output length/hash')
 elif r['format']=='zip':
  with zipfile.ZipFile(io.BytesIO(data))as z:
   check(len(z.filelist)==r['members'] and z.testzip()is None,'ZIP')
 else:raise ValueError('unexpected format')
def assay(inv):
 d=json.loads(inv.read_text(encoding='utf8'));image=root/d['image']
 check(image.resolve().parent==root and image.name==d['image'],'relative image name')
 with image.open('rb')as f:
  check(image.stat().st_size==d['size'] and file_digest(f,'sha256').hexdigest()==d['image_sha256'],'physical disk hash')
  used=set();seen=set()
  for r in d['entries']:
   check(r['inode']not in seen,'repeated inode')
   seen.add(r['inode']);pieces=[]
   check(len(r['runs'])>1 and sum(n for p,n in r['runs'])==r['size'],'fragment lengths')
   check(r['gaps']==[p2-p-n for (p,n),(p2,n2)in zip(r['runs'],r['runs'][1:])]and all(r['gaps']),'fragment gaps')
   k=d['fragment']
   for j,(p,n)in enumerate(r['runs']):
    check(d['partition']<=p<p+n<=d['size']and(p-d['partition'])%k==0,'physical coordinate')
    check(j==len(r['runs'])-1 or n%k==0,'partial interior block')
    blocks=set(range(p,p+n,k));check(not(used&blocks),'cross-linked allocation');used.update(blocks)
    f.seek(p);b=f.read(n);check(len(b)==n,'short read');pieces.append(b)
   data=b''.join(pieces);verify(r,data)
   for fault in (data[:-1],data[:len(data)//2]+bytes([data[len(data)//2]^1])+data[len(data)//2+1:]):
    try:verify(r,fault)
    except ValueError:pass
    else:raise ValueError('failed to reject altered bytes')
 print('Verified frozen inventory:',inv.name)
if __name__=='__main__':
 targets=sys.argv[1:]or ['CentOS-6.1-x86_64-LiveCD.inventory.json','Fedora-12-x86_64-Live.inventory.json']
 for n in targets:assay(root/n)