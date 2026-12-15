"""Open the embedded Linux volume of a public distribution; do not mount or execute it."""
from fetch_e import check,download,record,sha,store,root
from pathlib import Path
import requests,sys,shutil,subprocess
items={
 'f12ik':('Fedora-12-i686-Live-KDE','1bb64a4eedecf4730b47fcbb6c17b49d6deaccf7b00b17dd7b1091af57cf1c1e','12','i686'),
 'f12k':('Fedora-12-x86_64-Live-KDE','623c9e8ca7755d9e7723519992b4fa7d0df22ec00b4490bec8e16f64b1dd8c19','12','x86_64'),
 'f11ik':('Fedora-11-i686-Live-KDE','543bb77cc3e2618f6d445ac346b046d0520df35cd6444c5040aebb85ca7fa2eb','11','i686'),
 'f11i':('Fedora-11-i686-Live','6bbb8842bfd64e948cccd4046394a1ab67a18f62e97c36133a8fe1a10c40cfcb','11','i686')
}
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
def get(key):
 tag,digest,version,arch=items[key]
 path=f'fedora/linux/releases/{version}/Live/{arch}/'
 pub='https://archives.fedoraproject.org/pub/archive/'+path
 source='https://mirror.math.princeton.edu/pub/fedora-archive/'+path
 name=tag+'.iso';manifest=pub+tag+'-CHECKSUM'
 ref=root/(tag+'.sums')
 if not ref.exists():
  with requests.get(manifest,timeout=25)as r:
   r.raise_for_status();check(len(r.content)<20000)
   record(ref,r.content)
 check(any(l.split()==[digest,name]or l.split()==[digest,'*'+name]for l in ref.read_text('ascii').splitlines()),'publisher digest')
 iso=download(source+name,name,digest)
 outer='LiveOS/squashfs.img';inner='LiveOS/ext3fs.img'
 squash=extract(iso,outer,root/(tag+'.squashfs'),810000000)
 raw=extract(squash,inner,root/(tag+'.img'),3600000000)
 report=dict(image=raw.name,image_sha256=sha(raw,'sha256'),size=raw.stat().st_size,source=source+iso.name,official=pub+iso.name,archive_sha256=digest,archive_bytes=iso.stat().st_size,archive_manifest=manifest,squash_path=outer,inner_path=inner,squash_sha256=sha(squash,'sha256'))
 store(tag,report);print(report,flush=True)
if __name__=='__main__':get(sys.argv[1])