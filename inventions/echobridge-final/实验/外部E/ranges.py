"""Public software archive acquisition. Verify published hashes before any unpacking. No mounting."""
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
def download(source,name,expected,max_bytes=810000000,algo="sha256"):
 p=root/name
 if not p.exists():
  with requests.get(source,headers={'Range':'bytes=0-127','Accept-Encoding':'identity'},timeout=20,stream=True)as r:
   check(r.status_code==206,'range not available')
   size=int(r.headers['Content-Range'].split('/')[-1]);check(size<=int(max_bytes),'size cap')
  block=8*1024**2
  t=p.with_suffix('.download')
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
  with cf.ThreadPoolExecutor(2)as e:list(e.map(fetch,range(0,size,block)))
  check(sha(t,algo)==expected,'archive checksum mismatch')
  t.replace(p)
 check(sha(p,algo)==expected,'archive checksum mismatch')
 return p

