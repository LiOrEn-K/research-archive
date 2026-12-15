"""Public Raspberry Pi OS Lite acquisition. Verify SHA256 before any unpacking. No mounting."""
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
def download(source,name,expected,max_bytes=470000000):
 p=root/name
 if not p.exists():
  with requests.get(source,headers={'Range':'bytes=0-127','Accept-Encoding':'identity'},timeout=20,stream=True)as r:
   check(r.status_code==206,'range not available')
   size=int(r.headers['Content-Range'].split('/')[-1]);check(size<=int(max_bytes),'size cap')
  block=8*1024**2
  t=p.with_suffix('.zip.partial')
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
tag="2021-05-07-raspios-buster-armhf-lite"
official='https://downloads.raspberrypi.com/raspios_lite_armhf/images/raspios_lite_armhf-2021-05-28/'
expected='c5dad159a2775c687e9281b1a0e586f7471690ae28f2f2282c90e7d59f64273c'
def run():
 import zipfile,shutil
 manifest=tag+'.zip.sha256'
 checkfile=root/manifest
 if not checkfile.exists():
  r=requests.get(official+manifest,timeout=15);r.raise_for_status();check(len(r.content)<1000)
  record(checkfile,r.content)
 check(checkfile.read_text('ascii').split()==[expected,tag+'.zip'],'published SHA256 differs')
 source=download(official+tag+'.zip',tag+'.zip',expected)
 with zipfile.ZipFile(source)as z:
  raw=root/(tag+'.img')
  m,=z.infolist();check(m.filename==raw.name and m.file_size==0x6fc00000)
  if not raw.exists():
   tmp=raw.with_suffix('.img.partial')
   with z.open(m)as data,tmp.open('wb')as out:shutil.copyfileobj(data,out,1024**2)
   check(tmp.stat().st_size==m.file_size);tmp.replace(raw)
  report=dict(image=raw.name,image_sha256=sha(raw,'sha256'),size=raw.stat().st_size,source=official+source.name,archive_sha256=expected,archive_bytes=source.stat().st_size,archive_manifest=official+manifest)
  path=root/(tag+'.source.json');data=json.dumps(report,indent=1).encode()
  if path.exists():check(path.read_bytes()==data,'image changed')
  else:record(path,data)
  print(report,flush=True)
if __name__=='__main__':run()