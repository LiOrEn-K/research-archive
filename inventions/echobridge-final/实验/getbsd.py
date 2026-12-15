from pathlib import Path
import requests,json,hashlib,concurrent.futures as cf,time,re,shutil,tempfile,subprocess,sys
P=Path
def get(v,arch):
 filename=f'install{v}.img';vname='.'.join(v)
 urls=[x+f'{vname}/{arch}/'for x in (('https://cdn.openbsd.org/pub/OpenBSD/',)if v in ['79','80']else())+('https://mirror.yandex.ru/pub/OpenBSD/','https://ftp.eu.openbsd.org/pub/OpenBSD/','https://ftp.fau.de/pub/OpenBSD/')]
 dest=P('数据',arch+v);dest.mkdir(exist_ok=True)
 for root in urls:
  try:
   h=requests.get(root+'SHA256',timeout=15);h.raise_for_status()
   check=dict(re.findall(r'^SHA256 \(([^)]+)\) = ([0-9a-f]{64})',h.text,re.M))[filename]
   img=dest/filename
   if not img.exists():
    with requests.get(root+filename,timeout=(10,90),stream=True) as r:
     r.raise_for_status()
     with open(img.with_suffix('.partial'),'wb')as f:
      for block in r.iter_content(2**19):
       f.write(block);assert f.tell()<900000000
     with img.with_suffix('.partial').open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==check
    img.with_suffix('.partial').replace(img)
   with img.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==check
   (dest/'SHA256').write_bytes(h.content)
   meta=dict(image=filename,sha256=check,base=root,arch=arch,version=vname)
   (dest/'source.json').write_text(json.dumps(meta,indent=2),'utf8')
   print(meta,flush=True);return
  except Exception as e:print(root,type(e).__name__,str(e)[:90],flush=True)
 print('FAILED',v,arch,flush=True)
if __name__=='__main__':
 with cf.ThreadPoolExecutor(3)as ex:list(ex.map(lambda z:get(*z),[(v,a)for v in ('79','76','80')for a in ('i386','amd64')]))