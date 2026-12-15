"""Pinned, read-only distribution samples. Extract a partition as a raw stream.
Requires Python >= 3.11 and requests. No command or path comes from the archive."""
from ranges import *
import struct, tarfile, zlib
items={
 'db10': ('debian-10-generic-amd64-20220812-1105','https://cloud.debian.org/images/cloud/buster/20220812-1105/','.tar.xz','sha512','049c6b3c319367885e3dc4583d6e08f1b5f0ed971d0972049cc75ff6727d7552461afd79b7f0a460586d4745c1a1c646ad4d22e2697cb278d84e51926bc2e70a'),
 'u1010':('ubuntu-10.10-server-cloudimg-amd64','https://cloud-images.ubuntu.com/releases/10.10/release/','.tar.gz','sha256','51169b54132e9e80b1242c78f26c546deeefb287bad6f41ceae95b6cdfd90659')
}
def acquire(key):
 tag,base,suffix,algo,digest=items[key]
 file=tag+suffix; man=base+algo.upper()+'SUMS'; ref=root/(tag+'.sums')
 if not ref.exists():
  with requests.get(man,timeout=25)as r:
   r.raise_for_status();check(0<len(r.content)<200000)
   record(ref,r.content)
 sums={b.lstrip('*'):a for line in ref.read_text('utf8').splitlines() if len(row:=line.split())==2 for a,b in [row]}
 check(sums[file]==digest,'publisher digest')
 p=download(base+file,file,digest,820000000,algo)
 return p,dict(source=base+file,archive_sha256=sha(p,'sha256'),archive_bytes=p.stat().st_size,archive_manifest=man,published={algo:digest}),sums
def store(tag,data):
 p=root/(tag+'.source.json')
 raw=json.dumps(data,indent=1).encode()
 if p.exists():check(p.read_bytes()==raw,'source changed')
 else:record(p,raw)
def unpack(key):
 p,origin,sums=acquire(key);tag=items[key][0]
 dst=root/(tag+'.img');tmp=dst.with_suffix('.img.new')
 with tarfile.open(p,'r:*')as ar:
  first=ar.next()
  check(first.isfile()and first.size<=4300000000,'raw partition required')
  h=hashlib.sha512();pos=0
  with ar.extractfile(first)as f:
   b=f.read(2**20)
   if key=='db10':
    check(first.name=='disk.raw' and b[512:520]==b'EFI PART' and b[510:512]==b'\x55\xaa')
    check(struct.unpack_from('<QII',b,584)==(2,128,128))
    check(zlib.crc32(b[1024:1024+128*128])==struct.unpack_from('<I',b,600)[0])
    lo,hi=struct.unpack_from('<QQ',b,1056); check(lo==262144 and hi==4194270)
    origin['disk_sha512']=sums[tag+'.raw']
    start=lo*512;end=(hi+1)*512
   else:
    check(b[1080:1082]==b'\x53\xef','not a Linux partition')
    start=0;end=first.size
   check(0<=start<end<=first.size)
   origin.update(disk_bytes=first.size,member=first.name,start_byte=start)
   with tmp.open('wb')as g:
    while b:
     h.update(b)
     if pos<end and pos+len(b)>start:g.write(b[max(0,start-pos):end-pos])
     pos+=len(b);b=f.read(2**20)
   check(pos==first.size and tmp.stat().st_size==end-start,'lengths')
   if 'disk_sha512'in origin:check(h.hexdigest()==origin['disk_sha512'],'raw disk digest')
 imgsha=sha(tmp,'sha256')
 if dst.exists():check(sha(dst,'sha256')==imgsha);tmp.unlink()
 else:tmp.replace(dst)
 meta=dict(image=dst.name,image_sha256=imgsha,size=dst.stat().st_size,**origin)
 store(tag,meta);print(meta,flush=True)
if __name__=='__main__':unpack(sys.argv[1])