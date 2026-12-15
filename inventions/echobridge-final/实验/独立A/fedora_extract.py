from fedora_fetch import *
def seven():
 tool=shutil.which('7z') or 'C:/Program Files/7-Zip/7z.exe'
 check(Path(tool).is_file(),'install 7-Zip 26.06 or newer')
 return tool
def extract(archive,rel,target,limit):
 if not target.exists():
  p=target.with_suffix(target.suffix+'.partial')
  with p.open('wb')as fout,subprocess.Popen([seven(),'x','-so',archive.name,rel],stdout=subprocess.PIPE,cwd=root)as proc:
   while b:=proc.stdout.read(2**20):
    fout.write(b)
    if fout.tell()>limit:proc.kill();raise ValueError('size cap')
   check(proc.wait()==0 and fout.tell()>0,'7z failed')
  p.replace(target)
 return target
def stage1():
 iso,expected=get()
 squash=extract(iso,'LiveOS/squashfs.img',root/(tag+'.squashfs'),740000000)
 return iso,squash,expected
def main():
 iso,squash,expected=stage1()
 inner='LiveOS/ext3fs.img'
 raw=extract(squash,inner,root/(tag+'.img'),3221225472)
 check(raw.stat().st_size==3221225472,'image size')
 obj=dict(image=raw.name,image_sha256=sha(raw,'sha256'),size=raw.stat().st_size,source=base+iso.name,official=official+iso.name,archive_sha256=expected,archive_bytes=iso.stat().st_size,archive_manifest=official+tag+'-CHECKSUM',squash_path='LiveOS/squashfs.img',inner_path=inner,squash_sha256=sha(squash,'sha256'))
 record(root/(raw.stem+'.source.json'),json.dumps(obj,indent=1).encode())
 print(raw.name,obj['image_sha256'],flush=True)
if __name__=='__main__':main()