"""Remove access to the unit holding the last byte, using true extent metadata.
Do not fill in missing DEFLATE payloads. Recompute only the deterministic gzip trailer.
For public benchmark images only; the original bytes are used for post-judgment."""
import json,sys,mmap,zlib,hashlib,struct,collections
from pathlib import Path
P=Path(__file__).resolve().parent
sys.path.insert(0,str(P/'next'))
from erasure import header
def run(root,out):
 files=[*sorted(root.glob('数据/*/*inventory.json')),*sorted(root.glob('独立A/*.inventory.json')),*sorted(root.glob('外部C/*.gzip-ref.json')),*sorted(root.glob('外部D/openSUSE-11.4*.inventory.json')),*sorted(root.glob('外部D/openSUSE-12.2*.inventory.json')),*sorted(root.glob('外部E/*.inventory.json'))]
 assert len(files)==21 and not out.exists()
 data=[];total=collections.Counter()
 for p in files:
  q=json.loads(p.read_text('utf-8-sig'));img=p.parent/Path(q['image']).name
  with img.open('rb')as g,mmap.mmap(g.fileno(),0,access=mmap.ACCESS_READ)as disk:
   assert hashlib.sha256(disk).hexdigest()==q.get('sha256',q.get('image_sha256'))
   for entry in q['entries']:
    runs=entry['runs']
    if len(runs)<2:continue
    end=sum(runs[-1]);ident=dict(image=p.relative_to(root).as_posix(),p=runs[0][0])
    for unit in (512,4096):
     limit=(end-1)//unit*unit;pieces=[];s=0
     for offset,length in runs:
      if offset<limit+unit and limit<offset+length:
       length=max(0,limit-offset);pieces.append((offset,length));s+=length;break
      pieces.append((offset,length));s+=length
     assert s<entry['size']
     z=zlib.decompressobj(-15);crc=n=0;h=hashlib.sha256()
     for index,(off,length)in enumerate(pieces):
      for j in range(0,length,1048576):
       chunk=disk[off+j:off+min(j+1048576,length)]
       if index==j==0:chunk=chunk[header(chunk):]
       b=z.decompress(chunk);n+=len(b);h.update(b);crc=zlib.crc32(b,crc)
     rec=dict(lost=entry['size']-s,complete=bool(z.eof))
     if z.eof:
      trailer=struct.pack('<II',crc,n&0xffffffff)
      assert trailer.startswith(z.unused_data)and len(z.unused_data)==8-rec['lost']
      # Grading begins here, after reconstructing every missing trailer byte.
      restored=hashlib.sha256()
      for offset,length in pieces:restored.update(disk[offset:offset+length])
      restored.update(trailer[len(z.unused_data):])
      assert h.hexdigest()==entry['output_sha256'] and restored.hexdigest()==entry['sha256']
      total['repair_'+str(unit)]+=1;rec.update(verified=True,crc_bytes=min(4,len(z.unused_data)))
     ident[str(unit)]=rec
    data.append(ident)
  print(p.name,len(data),dict(total),flush=True)
 assert len(data)==534
 tmp=out.with_suffix('.writing')
 with tmp.open('x',encoding='utf-8')as g:json.dump(dict(count=dict(total),rows=data),g,separators=(',',':'),ensure_ascii=False)
 tmp.replace(out)
if __name__=='__main__':
 if not __debug__:raise SystemExit('Run without -O')
 run(*map(Path,sys.argv[1:]))