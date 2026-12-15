"""Post-hoc endpoint check for all sectors where two extrapolations differ."""
from pathlib import Path
import hashlib,struct,json,sys
from ffs_extended import decode
def run(path):
 d=bytearray(Path(path).read_bytes());key=Path(path).stem[-2:]
 stats=json.loads(Path(__file__).with_name('sector'+key+'.json').read_text('utf-8-sig'))
 assert hashlib.sha256(d).hexdigest()==stats['image_sha256']
 off,=[struct.unpack_from('<I',d,454+16*i)[0]*512 for i in range(4) if d[450+i*16]==0xa6]
 bs,fs=struct.unpack_from('<II',d,off+8192+48);u=bs//fs;out=[]
 for entry in stats['runs']:
  if not entry.get('divergent'):continue
  p=entry['start'];at=entry['offset']
  old=d[at:at+512];d[at:at+512]=b'\xff'*512
  a=struct.unpack_from('<I',d,at-4)[0] if at!=p+12*bs else (at-off)//fs
  b=struct.unpack_from('<I',d,at+512)[0]
  r=dict(start=p,offset=at)
  for key,first in [('left',a+u),('right',b-128*u)]:
   struct.pack_into('<128I',d,at,*(first+j*u for j in range(128)))
   hits=decode(d)['results']
   r[key]=[item['sha256'] for item in hits if item['start']==p]
  d[at:at+512]=old
  print(r,file=sys.stderr,flush=True)
  out.append(r)
 return out
if __name__=='__main__': print(json.dumps(run(sys.argv[1]),indent=1))

