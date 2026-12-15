"""Read-only ext4 controls, 4 KiB partition images, no directories or answer lists.
Run each branch separately. Only fragmented gzip hit coordinates and digests are saved.
No contents are written; full stream limits also apply to false positives.
"""
import sys,struct,mmap,json,zlib,hashlib,collections
from pathlib import Path
B=4096
CAP=256<<20
GZ=b'\x1f\x8b\x08'
class Reject(ValueError): pass
def require(ok,msg='layout'):
 if not ok:raise Reject(msg)
def u(b,p,q=4):return int.from_bytes(b[p:p+q],'little')
def header(t):
 magic,count,capacity,depth,gen=struct.unpack_from('<4HI',t)
 require(magic==0xf30a and 0<count<=capacity==(len(t)-12)//12 and depth<=5,'node header')
 return count,depth
def parse(d,t,at=0,level=None,seen=None):
 if seen is None:seen=set()
 count,depth=header(t)
 require(level is None or level==depth,'depth')
 runs=[]
 for j in range(count):
  pos=12+j*12
  require(u(t,pos)==at,'hole or unsorted')
  if depth:
   b=(u(t,pos+4)+(u(t,pos+8,2)<<32))*B
   require(0<b<=len(d)-B and b not in seen and len(seen)<1024,'invalid index')
   seen.add(b)
   more,at=parse(d,d[b:b+B],at,depth-1,seen)
   runs.extend(more)
  else:
   l=u(t,pos+4,2);b=(u(t,pos+8)+(u(t,pos+6,2)<<32))*B
   require(0<l<=32768 and 0<b<=len(d)-l*B,'invalid extent')
   runs.append([b,l*B]);at+=l
 return runs,at
def ordered(d,t):
 raw,n=parse(d,t)
 require(n*B<=CAP,'input cap')
 for (p,l),(q,z)in zip(sorted(raw),sorted(raw)[1:]):require(p+l<=q,'reuse')
 out=[]
 for p,l in raw:
  if out and sum(out[-1])==p:out[-1][1]+=l
  else:out.append([p,l])
 return out
def stream(d,runs,size):
 # Plain gzip decoding checks the CRC32 and ISIZE in the first member's trailer.
 # Without inode size the first member must end inside the final allocated block.
 total=sum(v for p,v in runs)
 if size is not None:require(total-B<size<=total,'inode size')
 z=zlib.decompressobj(31)
 h=hashlib.sha256();o=hashlib.sha256()
 compressed=output=0
 for p,l in runs:
  for a in range(p,p+l,65536):
   buf=d[a:min(p+l,a+65536)]
   raw=z.decompress(buf,CAP+1-output)
   output+=len(raw);require(output<=CAP and not z.unconsumed_tail,'output cap')
   used=len(buf)-len(z.unused_data);compressed+=used
   o.update(raw);h.update(buf[:used])
   if z.eof:
    require(total-B<compressed<=total,'tail')
    if size is not None:require(compressed==size,'trailing bytes')
    physical=[v.copy()for v in runs]
    physical[-1][1]-=total-compressed
    return dict(runs=physical,size=compressed,output_size=output,sha256=h.hexdigest(),output_sha256=o.hexdigest())
 raise Reject('unfinished')
def leaves(d,stat):
 # Probe *every* 4096-byte-aligned location. No superblock or inode-table lookup.
 for off in range(0,len(d)-B+1,B):
  stat['blocks']+=1
  if d[off:off+2]!=b'\x0a\xf3':continue
  stat['magic']+=1
  t=d[off:off+B]
  try:
   count,depth=header(t)
   if depth:continue
  except Reject:continue
  stat['external_leaves']+=1
  yield t,None,off
def full(d,stat):
 # No directory or prior inode numbers. Classic 32-byte ext4 descriptors only.
 sb=d[1024:2048]
 require(sb[56:58]==b'\x53\xef' and u(sb,20)==0 and u(sb,24)==2)
 require(not u(sb,96)&(0x10|0x80) and u(sb,254,2)in(0,32))
 require(u(sb,4)*B==len(d))
 count,per,sz=u(sb,0),u(sb,40),u(sb,88,2)
 require(0<per<=B*8 and sz>=128 and not B%sz)
 for g in range((count+per-1)//per):
  gd=d[B+32*g:B+32*(g+1)];bit=u(gd,4)*B;table=u(gd,8)*B
  require(0<bit<=len(d)-B and 0<table<=len(d)-per*sz)
  mask=d[bit:bit+B]
  for i in range(min(per,count-per*g)):
   stat['inode_slots']+=1
   if not mask[i//8]&(1<<(i%8)):continue
   stat['allocated']+=1
   p=table+i*sz;ino=d[p:p+sz]
   if u(ino,0,2)&0xf000!=0x8000 or not u(ino,26,2) or u(ino,20):continue
   stat['regular']+=1
   if not u(ino,32)&0x80000:continue
   size=u(ino,4)+(u(ino,108)<<32)
   if not B<size<=CAP:continue
   stat['eligible']+=1
   yield ino[40:100],size,p
def probe(d,method):
 stat=collections.Counter();found=[]
 for t,length,p in (leaves if method=='leaf'else full)(d,stat):
  try:
   rr=ordered(d,t)
   if sum(v for _,v in rr)<=B:continue
   stat['mapped']+=1
   if d[rr[0][0]:rr[0][0]+3]!=GZ:continue
   stat['gzip_magic']+=1
   h=stream(d,rr,length)
   stat['strict_member']+=1
   if len(rr)>1:
    stat['fragmented']+=1
    found.append(dict(pointer_record=p,depth=u(t,6,2),**h))
  except Reject as ex:stat['reject_'+str(ex)]+=1
  except zlib.error:stat['gzip_error']+=1
 return dict(operations=dict(stat),fragmented=found)
def write(dst,payload):
 dst=Path(dst);require(not dst.exists(),'choose a new output file')
 tmp=dst.with_suffix('.tmp')
 with tmp.open('x',encoding='utf-8')as f:json.dump(payload,f,indent=1)
 tmp.rename(dst)
def scan(method,dst,files):
 require(method in('leaf','inode') and files)
 rows=[]
 for image in files:
  with image.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as d:
   result=dict(image=image.name,image_sha256=hashlib.sha256(d).hexdigest(),**probe(d,method))
   print(image.name,result['operations'],flush=True)
   rows.append(result)
 write(dst,dict(method=method,source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),images=rows))
if __name__=='__main__':scan(sys.argv[1],sys.argv[2],list(map(Path,sys.argv[3:])))
