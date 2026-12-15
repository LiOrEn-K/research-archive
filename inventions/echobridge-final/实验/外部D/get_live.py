"""Public Live ISO acquisition. Verify SHA256 before any unpacking. No mounting."""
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
  t=p.with_suffix('.iso.partial')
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
  check(sha(t,algo)==expected,'archive checksum mismatch')
  t.replace(p)
 check(sha(p,algo)==expected,'archive checksum mismatch')
 return p

def prof(key):
 k=int(key)
 tag=f'Fedora-{k}-x86_64-Live-KDE'
 official=f'https://archives.fedoraproject.org/pub/archive/fedora/linux/releases/{k}/Live/x86_64/'
 mirror=f'https://mirror.math.princeton.edu/pub/fedora-archive/fedora/linux/releases/{k}/Live/x86_64/'
 manifest=(tag if k<15 else tag[:-4])+'-CHECKSUM'
 expected={13:'789d7090d39230f0e9b16ed3276974223c120db3120c48e53fa95a6f1604c650',14:'d0d3890a55e1febf5df5f3624d7f3d57f45a062e9ed21f57119d90c2b2bf27b5',15:'bc8bdb07abc8b8399f7c54dc7ae7a7ee3ea26d262b3ab974700d226d386e3ede'}[k]
 return tag,official,mirror,manifest,expected
def get(key):
 tag,official,mirror,manifest,expected=prof(key)
 name=tag+'.iso';p=root/manifest
 if not p.exists():
  with requests.get(official+manifest,timeout=25)as r:
   r.raise_for_status();check(len(r.content)<20000)
   record(p,r.content)
 check(any(l.split()[0]==expected and l.split()[-1].lstrip('*')==name for l in p.read_text('ascii').splitlines()if l.strip()),'published SHA256 differs')
 return download(mirror+name,name,expected)
if __name__=='__main__':print(get(sys.argv[1]))
