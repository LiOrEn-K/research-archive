"""Ubuntu 9.10 archive acquisition and SHA-256 range downloader shared with the Fedora loader."""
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
def download(source,name,expected,max_bytes=250000000):
 p=root/name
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
  check(sha(t,'sha256')==expected,'archive SHA256 mismatch')
  t.replace(p)
 check(sha(p,'sha256')==expected,'archive SHA256 mismatch')
 return p
def get(arch='amd64'):
 import tarfile
 url='https://cloud-images.ubuntu.com/releases/9.10/release/'
 name='ubuntu-9.10-server-uec-'+arch+'.tar.gz'
 m=root/'ubuntu910.SHA256SUMS'
 if not m.exists():
  r=requests.get(url+'SHA256SUMS',timeout=20);r.raise_for_status()
  record(m,r.content)
 expected=dict((a[1].lstrip('*'),a[0]) for x in m.read_text().splitlines() if len(a:=x.split())==2)[name]
 p=download(url+name,name,expected)
 with tarfile.open(p,'r:gz')as f:
  item=f.next()
  print(item.name,item.size,len(item.sparse or []),flush=True)
  with f.extractfile(item)as img:
   b=img.read(2048)
   print('super',b[1080:1082].hex(),b[1116:1128].hex(),flush=True)
  raw=root/('karmic-server-uec-'+arch+'.img')
  check(raw.name==item.name and item.size<=2400000000)
  if not raw.exists():
   q=raw.with_suffix('.img.partial')
   with f.extractfile(item)as img,q.open('wb')as out:
    while b:=img.read(2**20):out.write(b)
   check(q.stat().st_size==item.size)
   q.replace(raw)
  obj=dict(image=raw.name,image_sha256=sha(raw,'sha256'),size=raw.stat().st_size,source=url+name,archive_sha256=expected,archive_bytes=p.stat().st_size,archive_manifest=url+'SHA256SUMS')
  record(root/(raw.stem+'.source.json'),json.dumps(obj,indent=1).encode())
  print(raw.name,obj['image_sha256'],flush=True)
 return p
if __name__=='__main__':get(*sys.argv[1:])