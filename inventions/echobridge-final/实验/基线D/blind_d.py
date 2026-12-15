"""Read only the two ext-family images. No paths, inode data, allocation map or references.
First gzip member per aligned candidate. Freeze all attempts before scoring in score_d.py.
"""
from pathlib import Path
import gzip,hashlib,json,mmap,struct,sys,zlib
ROOT=Path(__file__).resolve().parent
NAMES=('openSUSE-11.4-KDE-LiveCD-x86_64','openSUSE-12.2-KDE-LiveCD-x86_64')
CAP=256*1024**2
MODES=('linear','skip','table')
def check(x,why):
 if not x:raise ValueError(why)
def sha(data):return hashlib.sha256(data).hexdigest()
def dump(out,d,compress=False):
 data=json.dumps(d,sort_keys=True,indent=None if compress else 1).encode('ascii')
 if compress:data=gzip.compress(data,compresslevel=4,mtime=0)
 if out.exists():
  prior=out.read_bytes()
  check((gzip.decompress(prior)==gzip.decompress(data)) if compress else prior==data,'result changed: '+out.name)
 else:
  tmp=out.with_suffix(out.suffix+'.tmp');tmp.write_bytes(data);tmp.replace(out)
 return sha(out.read_bytes())
def paths(b,start,bs,mode,tables):
 fan=bs//4
 if mode=='linear':
  yield from range(start,min(start+CAP,len(b)),bs)
  return
 for j in range(12):yield start+j*bs
 ptr=start+12*bs
 def table(q):
  check(0<=q<=len(b)-bs,'table beyond end')
  tables.append(q)
  for p, in struct.iter_unpack('<I',b[q:q+bs]):
   check(0<p<len(b)//bs,'invalid pointer')
   yield p*bs
 if mode=='skip':
  p=ptr+bs
  for j in range(fan):yield p+j*bs
  p+=bs*(fan+1)
  for _ in range(fan):
   p+=bs
   for j in range(fan):yield p+j*bs
   p+=bs*fan
 elif mode=='table':
  for p in table(ptr):yield p
  for leaf in table(p+bs):yield from table(leaf)
def decode(b,start,bs,mode):
 z=zlib.decompressobj(31);h=hashlib.sha256();o=hashlib.sha256()
 total=plain=0;seen=set();tables=[];runs=[];failure='unterminated'
 try:
  for p in paths(b,start,bs,mode,tables):
   check(p not in seen and total<CAP and plain<2**31 and p<len(b),'input bounds')
   seen.add(p)
   if runs and sum(runs[-1])==p:runs[-1][1]+=bs
   else:runs.append([p,bs])
   buf=b[p:p+bs];raw=z.decompress(buf)
   used=len(buf)-len(z.unused_data);total+=used;h.update(buf[:used]);o.update(raw);plain+=len(raw)
   if z.eof:
    check(not z.unconsumed_tail,'unconsumed data')
    runs[-1][1]-=bs-used
    return dict(ok=True,runs=runs,tables=tables,size=total,sha256=h.hexdigest(),output_size=plain,output_sha256=o.hexdigest())
 except (ValueError,zlib.error)as ex:failure=str(ex)
 return dict(ok=False,offered_runs=runs,tables=tables,reason=failure)
def scan(folder,label):
 file=folder/(label+'.img')
 with file.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as b:
  digest=sha(b);check(b[1080:1082]==b'\x53\xef','ext magic')
  bs=1024<<struct.unpack_from('<I',b,1048)[0];check(bs==4096,'expected 4096-byte blocks')
  flags=struct.unpack_from('<I',b,1120)[0]
  attempts={}
  for p in range(0,len(b),bs):
   if b[p:p+3]==b'\x1f\x8b\x08':
    attempts[str(p)]={m:decode(b,p,bs,m)for m in MODES}
  obj=dict(image=file.name,size=len(b),image_sha256=digest,block_size=bs,incompat_flags=flags,attempts=attempts)
 dst=ROOT/(label+'.blind.json.gz')
 print(label,len(attempts),[sum(r[m]['ok']for r in attempts.values())for m in MODES],dump(dst,obj,True),flush=True)
if __name__=='__main__':
 folder=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT.parent/'外部D'
 for name in NAMES:scan(folder,name)
