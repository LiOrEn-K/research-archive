"""Extract only the public LiveOS installation filesystem; never mount or execute it."""
from f12_fetch import *
import shutil,subprocess
def extract(path,rel,dest,cap):
 tool=shutil.which('7z') or 'C:/Program Files/7-Zip/7z.exe'
 check(Path(tool).is_file(),'7z needed')
 if not dest.exists():
  temp=dest.with_suffix(dest.suffix+'.partial')
  with temp.open('wb')as f,subprocess.Popen([tool,'x','-so',path.name,rel],cwd=root,stdout=subprocess.PIPE) as proc:
   while b:=proc.stdout.read(2**20):
    f.write(b)
    if f.tell()>cap:
     proc.kill();raise ValueError('size limit')
   check(proc.wait()==0 and f.tell()>0,'extraction failure')
  temp.replace(dest)
 check(0<dest.stat().st_size<=cap)
 return dest
def run():
 iso=get()
 squash=extract(iso,'LiveOS/squashfs.img',root/(tag+'.squashfs'),700000000)
 raw=extract(squash,'LiveOS/ext3fs.img',root/(tag+'.img'),7300000000)
 report=dict(image=raw.name,image_sha256=sha(raw,'sha256'),size=raw.stat().st_size,source=mirror+iso.name,official=official+iso.name,archive_sha256=expected,archive_bytes=iso.stat().st_size,archive_manifest=official+manifest,squash_path='LiveOS/squashfs.img',inner_path='LiveOS/ext3fs.img',squash_sha256=sha(squash,'sha256'))
 path=root/(tag+'.source.json');data=json.dumps(report,indent=1).encode()
 if path.exists():check(path.read_bytes()==data,'image changed')
 else:record(path,data)
 print(report)
if __name__=='__main__':run()