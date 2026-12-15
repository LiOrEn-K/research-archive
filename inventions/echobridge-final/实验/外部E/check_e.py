"""Post-hoc extent and output verification. Not a blind search or a source of recovery hints."""
from pathlib import Path
import sys,json,zlib,hashlib,struct
from collections import Counter
root=Path(__file__).resolve().parent
def check(t,msg):
 if not t:raise ValueError(msg)
def sha(x):return hashlib.sha256(x).hexdigest()
def decode(raw):
 z=zlib.decompressobj(31)
 b=z.decompress(raw)
 check(z.eof and not z.unused_data and not z.unconsumed_tail,'one complete gzip member')
 return b
def run(tag):
 ref=json.loads((root/(tag+'.inventory.json')).read_text('utf8'))
 check(ref['image']==tag+'.img' and ref['fragment']==4096 and ref['partition']==0,'geometry')
 disk=root/ref['image']
 seen=set();blocks=set();hashes=set();fit=[];kinds=Counter();lengths=Counter()
 with disk.open('rb')as f:
  check(disk.stat().st_size==ref['size']and hashlib.file_digest(f,'sha256').hexdigest()==ref['image_sha256'],'disk hash')
  def read(p,n):
   f.seek(p);d=f.read(n);check(len(d)==n,'short read');return d
  sb=read(1024,1024)
  check(sb[56:58]==b'\x53\xef'and int.from_bytes(sb[24:28],'little')==2,'superblock')
  check(int.from_bytes(sb[4:8],'little')*4096<=ref['size'],'block count')
  for r in ref['entries']:
   check(r['inode'] not in seen and r['format']=='gzip','inode or stream type')
   seen.add(r['inode'])
   group,i=divmod(r['inode']-1,int.from_bytes(sb[40:44],'little'))
   tbl=int.from_bytes(read(4096+group*max(32,int.from_bytes(sb[254:256],'little'))+8,4),'little');sz=int.from_bytes(sb[88:90],'little')
   inode=read(4096*tbl+i*sz,sz)
   check(int.from_bytes(inode[4:8],'little')==r['size'],'inode length')
   kind='extent' if int.from_bytes(inode[32:36],'little')&0x80000 else 'pointers'
   kinds[kind]+=1
   runs=r['runs'];lengths[len(runs)]+=1
   check(len(runs)>1 and sum(n for p,n in runs)==r['size'],'fragment size')
   check([a-p-n for (p,n),(a,m)in zip(runs,runs[1:])]==r['gaps']and all(r['gaps']),'physical gaps')
   for j,(p,n)in enumerate(runs):
    check(0<=p<p+n<=ref['size']and p%4096==0 and(j==len(runs)-1 or n%4096==0),'span')
    cur=set(range(p,p+n,4096));check(not cur&blocks,'overlapping allocation');blocks.update(cur)
   raw=b''.join(read(p,n) for p,n in runs)
   check(sha(raw)==r['sha256'],'raw gzip')
   out=decode(raw)
   check(len(out)==r['output_size']and sha(out)==r['output_sha256'],'decoded bytes')
   hashes.add(r['sha256'])
   # Negative controls alter local copies, never the disk.
   broken=bytearray(raw);broken[-8]^=1
   for v in (raw[:-1],bytes(broken)):
    try:decode(v)
    except (ValueError,zlib.error):pass
    else:raise ValueError('accepted invalid gzip')
   if len(runs)==3 and max(runs[0][1],runs[1][1])<=65536 and runs[2][1]<=262144 and all(0<x<=524288 for x in r['gaps']):
    fit.append(r['inode'])
 report=dict(image=ref['image'],image_sha256=ref['image_sha256'],headers=ref['candidates'],fragmented=len(seen),kinds=dict(kinds),segments=dict(lengths),eligible_inodes=fit,unique_sha256=len(hashes),rejected_memory_faults=2*len(seen))
 print(report);return report,hashes
if __name__=='__main__':
 args=sys.argv[1:]or sorted(q.name[:-15] for q in root.glob('*.inventory.json'))
 a=[run(key)for key in args]
 report={'reports':[q for q,h in a],'unique_compressed':len(set.union(*(h for q,h in a)))}
 print('Distinct gzip SHA256:',report['unique_compressed'])
 if not sys.argv[1:]:
  path=root/'verification.json';data=(json.dumps(report,indent=1)+'\n').encode()
  if path.exists():check(path.read_bytes()==data,'verification mismatch')
  else:
   t=path.with_suffix('.tmp');t.write_bytes(data);t.replace(path)