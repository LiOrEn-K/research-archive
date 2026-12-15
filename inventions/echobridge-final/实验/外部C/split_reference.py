"""Derive gzip-only references and independent member classification. No raw bytes exported."""
from pathlib import Path
from itertools import accumulate
from collections import Counter
import json,io,zipfile,struct,zlib,hashlib
root=Path(__file__).resolve().parent
def require(v):
 if not v:raise ValueError('unexpected input')
def freeze(path,payload):
 b=(json.dumps(payload,indent=1)+'\n').encode()
 if path.exists():require(path.read_bytes()==b);return
 t=path.with_suffix('.part');t.write_bytes(b);t.replace(path)
def run(tag):
 d=json.loads((root/(tag+'.inventory.json')).read_text('utf8'))
 result={**d,'entries':[x for x in d['entries']if x['format']=='gzip']}
 result['scope']+='; gzip subset only; candidates count covers both gzip and ZIP before filtering'
 result['candidate_denominator']='gzip and ZIP header matches before fragmentation filter'
 freeze(root/(tag+'.gzip-ref.json'),result)
 print(tag,'gzip',len(result['entries']))
 for r in d['entries']:
  if r['format']!='zip':continue
  with (root/d['image']).open('rb')as f:
   def read(p,n):f.seek(p);return f.read(n)
   content=b''.join(read(p,n)for p,n in r['runs'])
  require(hashlib.sha256(content).hexdigest()==r['sha256'])
  cuts=list(accumulate(n for _,n in r['runs'][:-1]))
  with zipfile.ZipFile(io.BytesIO(content))as z:
   require(z.testzip()is None)
   methods=Counter();crossing=[];used=set()
   for i,t in enumerate(z.filelist):
    p=t.header_offset;require(content[p:p+4]==b'PK\x03\x04')
    flags,m=struct.unpack_from('<2H',content,p+6)
    require(not flags&1 and m==t.compress_type==0)
    a=p+30+sum(struct.unpack_from('<2H',content,p+26));b=a+t.compress_size
    require(b<=z.start_dir and t.file_size==b-a)
    require(zlib.crc32(content[a:b])==t.CRC)
    methods[m]+=1
    seam=[v for v in cuts if a<v<b]
    if seam:
     require(not used.intersection(seam));used.update(seam)
     crossing.append(dict(member=i,method=m,offset=a,length=b-a,crc=t.CRC,cuts=[v-a for v in seam]))
   report=dict(image=d['image'],inode=r['inode'],sha256=r['sha256'],size=r['size'],segments=len(r['runs']),methods=dict(methods),payload_cuts=len(used),other_cuts=[v for v in cuts if v not in used],crossing=crossing)
   freeze(root/(tag+'.zip-check.json'),report)
   print('ZIP',dict(methods),'cuts',len(used),'crossings',len(crossing))
if __name__=='__main__':
 for tag in ('CentOS-6.1-x86_64-LiveCD','Fedora-12-x86_64-Live'):run(tag)