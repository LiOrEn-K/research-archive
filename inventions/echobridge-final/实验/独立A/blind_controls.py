"""Blind read-only strong controls for the public A media, no file map as input.
Scan every aligned gzip magic, retain strict gzip CRC and length, then join results to the reference.
The table and skip controls use the classic 12-direct then 32-bit pointer layout hypothesis
even as a mismatch control on ext4. No inode or extent tree is used by the controls.
"""
import mmap,json,sys,struct,zlib,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parent
MEDIA={'N':'NetBSD-7.2-amd64-install.img','U':'karmic-server-uec-amd64.img','F':'Fedora-11-x86_64-Live-KDE.img'}
CAP=256*1024*1024
MODES=('linear','skip','table')
def check(x,why):
 if not x:raise ValueError(why)
def geometry(b,key):
 if key=='N':
  base,=[struct.unpack_from('<I',b,446+16*i+8)[0]*512 for i in range(4) if b[446+16*i+4]==0xa9]
  bs,frag=struct.unpack_from('<II',b,base+8192+48)
  check((bs,frag)==(16384,2048),'unsupported FFS')
 else:
  check(b[1080:1082]==b'\x53\xef','ext magic')
  base=0;bs=frag=1024<<struct.unpack_from('<I',b,1048)[0]
  check(bs==4096,'unsupported ext')
 return base,bs,frag
def paths(b,start,geom,mode):
 base,bs,frag=geom;fan=bs//4
 if mode=='linear':
  for p in range(start,min(start+CAP,len(b)),bs):yield p
  return
 for j in range(12):yield start+j*bs
 ptr=start+12*bs
 def table(q):
  check(base<=q<=len(b)-bs,'table beyond end')
  for p, in struct.iter_unpack('<I',b[q:q+bs]):
   check(p and base+p*frag<len(b),'null or invalid pointer')
   yield base+p*frag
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
  for leaf in table(p+bs):
   yield from table(leaf)
def decode(b,start,geom,mode):
 base,bs,frag=geom;z=zlib.decompressobj(31);compressed=hashlib.sha256();plain=hashlib.sha256()
 n=out=0;prev=None;segments=0;seen=set()
 for p in paths(b,start,geom,mode):
  check(p not in seen and n<CAP and out<2**31 and p<len(b),'input bounds')
  seen.add(p);segments+=int(prev!=p);prev=p+bs
  buf=b[p:p+bs];raw=z.decompress(buf)
  used=len(buf)-len(z.unused_data);n+=used;compressed.update(buf[:used]);plain.update(raw);out+=len(raw)
  if z.eof:
   check(not z.unconsumed_tail,'unconsumed data')
   return (n,compressed.hexdigest(),out,plain.hexdigest(),segments)
 raise ValueError('unterminated')
def scan(key):
 file=ROOT/MEDIA[key]
 with file.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as b:
  digest=hashlib.sha256(b).hexdigest()
  geom=geometry(b,key);base,bs,frag=geom
  starts=[];out={m:{}for m in MODES}
  at=base
  while True:
   p=b.find(b'\x1f\x8b\x08',at)
   if p<0:break
   if (p-base)%frag==0:starts.append(p)
   at=p+3
  for p in starts:
   for mode in MODES:
    try:out[mode][p]=decode(b,p,geom,mode)
    except (ValueError,zlib.error):pass
 result=dict(image=file.name,image_sha256=digest,base=base,block=bs,alignment=frag,starts=starts,success=out)
 print(key,'heads',len(starts),'valid',[len(out[m])for m in MODES],flush=True)
 return result
def score(key,res,ref):
 check(res['image_sha256']==ref['image_sha256'],'wrong disk')
 target={r['runs'][0][0]:r for r in ref['entries']}
 check(len(target)==len(ref['entries'])and target.keys()<=set(res['starts']),'start coverage')
 summary=dict(image=res['image'],aligned_heads=len(res['starts']),target_files=len(target),methods={})
 for mode,success in res['success'].items():
  ok=set();wrong=set()
  for start,r in target.items():
   if start not in success:continue
   n,h,o,u,ns=success[start]
   if (n,h,o,u)==(r['size'],r['sha256'],r['output_size'],r['output_sha256']):ok.add(r['id'])
   else:wrong.add(r['id'])
  failed={r['id']for r in target.values()}-ok
  summary['methods'][mode]=dict(valid_including_other=len(success),outside_target=len(set(success)-set(target)),exact=len(ok),unique_exact=len({r['sha256']for r in target.values() if r['id']in ok}),failed=len(failed),silent_mismatch=sorted(wrong),exact_ids=sorted(ok),failed_ids=sorted(failed))
  print(key,mode,'exact',len(ok),'failed',len(failed),'wrong',len(wrong),'other',len(set(success)-set(target)),flush=True)
 return summary
def publish(name,d):
 b=json.dumps(d,indent=1).encode('ascii')
 out=ROOT/name
 if out.exists():check(out.read_bytes()==b,'baseline changed: '+name)
 else:
  tmp=out.with_suffix('.tmp');tmp.write_bytes(b);tmp.replace(out)
def main(keys):
 # Freeze all observations before reading any reference data.
 scanned={k:scan(k)for k in keys}
 metadata=json.loads((ROOT/'A_reference.json').read_bytes())
 ref={d['image']:d for d in metadata}
 results={k:score(k,r,ref[r['image']])for k,r in scanned.items()}
 if keys==list(MEDIA):publish('A_controls.json',results)
if __name__=='__main__':main(sys.argv[1:]or list(MEDIA))
