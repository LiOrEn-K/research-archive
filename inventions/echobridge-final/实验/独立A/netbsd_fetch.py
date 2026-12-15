"""Public NetBSD install media acquisition. Only verified gzip archives produce a local image."""
from pathlib import Path
import hashlib,concurrent.futures as cf,gzip,time,sys,threading,json,re,requests,os
root=Path(__file__).resolve().parent
def check(cond,msg='invariant'):
 if not cond:raise ValueError(msg)
def sha(p,k='sha512'):
 with p.open('rb')as f:return hashlib.file_digest(f,k).hexdigest()
def record(p,d):
 t=p.with_suffix(p.suffix+'.new')
 t.write_bytes(d);t.replace(p)
def load(p,url):
 if not p.exists():
  r=requests.get(url,timeout=18);r.raise_for_status()
  check(0<len(r.content)<200000 and b'SHA512 (' in r.content)
  record(p,r.content)
 return dict(re.findall(r'^SHA512 \(([^)]+)\) = ([0-9a-f]{128})',p.read_text('ascii'),re.M))
def get(ver='7.2',arch='amd64',max_bytes='500000000'):
 tag='NetBSD-'+ver+'-'+arch
 official='https://archive.netbsd.org/pub/NetBSD-archive/NetBSD-'+ver+'/'
 base='https://ftp.fau.de/netbsd/images/'+ver+'/'
 name=tag+'-install.img.gz'
 source=base+name
 p=root/name
 mt=official+'images/SHA512';st=official+arch+'/binary/sets/SHA512'
 expected=load(root/(tag+'.images.sha512'),mt)[name]
 members=load(root/(tag+'.sets.sha512'),st)
 if not p.exists():
  with requests.get(source,headers={'Range':'bytes=0-127','Accept-Encoding':'identity'},timeout=20,stream=True)as r:
   check(r.status_code==206,'range not available')
   size=int(r.headers['Content-Range'].split('/')[-1]);check(size<=int(max_bytes),'size cap')
  block=8*1024**2
  t=p.with_suffix('.gz.partial')
  if not t.exists():
   with t.open('xb')as w:w.truncate(size)
  check(t.stat().st_size==size)
  state=p.with_suffix('.progress.json')
  parts=json.loads(state.read_text('utf8')) if state.exists() else {}
  start=time.monotonic();mutex=threading.Lock()
  local=threading.local()
  def fetch(lo):
   hi=min(lo+block,size)-1
   if str(lo)in parts:
    with t.open('rb')as f:
     f.seek(lo)
     if hashlib.sha256(f.read(hi-lo+1)).hexdigest()==parts[str(lo)]:return
   if not hasattr(local,'sess'):local.sess=requests.Session()
   for trial in range(3):
    try:
     with local.sess.get(source,headers={'Range':f'bytes={lo}-{hi}','Accept-Encoding':'identity'},timeout=35,stream=True)as r:
      check(r.status_code==206 and r.headers['Content-Range']==f'bytes {lo}-{hi}/{size}','bad range')
      d=r.content;check(len(d)==hi-lo+1)
     break
    except Exception as e:
     if trial==2:raise
     print(str(e)[:70],flush=True)
   with mutex:
    with t.open('r+b')as f:f.seek(lo);f.write(d)
    parts[str(lo)]=hashlib.sha256(d).hexdigest()
    record(state,json.dumps(parts,indent=1).encode())
    if len(parts)%8==0:print(len(parts),size//block+1,round(time.monotonic()-start,1),flush=True)
  with cf.ThreadPoolExecutor(5)as e:list(e.map(fetch,range(0,size,block)))
  check(sha(t)==expected,'archive SHA512 mismatch')
  t.replace(p)
 check(sha(p)==expected,'archive SHA512 mismatch')
 raw=p.with_suffix('')
 if not raw.exists():
  q=raw.with_suffix('.img.partial')
  with gzip.open(p,'rb')as f,q.open('wb')as w:
   while block:=f.read(2**20):
    w.write(block);check(w.tell()<=3*1024**3,'image cap')
  q.replace(raw)
 obj=dict(image=raw.name,image_sha256=sha(raw,'sha256'),size=raw.stat().st_size,source=source,official=official+'images/'+name,archive_sha512=expected,archive_bytes=p.stat().st_size,archive_manifest=mt,member_manifest=st,member_hashes=members)
 record(root/(tag+'.source.json'),json.dumps(obj,indent=1).encode())
 print(raw.name,obj['size'],obj['image_sha256'],flush=True)
if __name__=='__main__':get(*sys.argv[1:])