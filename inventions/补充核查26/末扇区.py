"""Known file head + known bad sector containing EOF; no extent-map input to replay.
Assume two extents, 4 KiB moves. No reread across gap. Missing ISIZE bytes inferred from zlib EOF."""
from pathlib import Path
import struct,zlib,hashlib,sys,json,mmap,os
if not __debug__:raise SystemExit('不要使用 -O')
P=Path(__file__).resolve().parent
base=P.parent
E=base/'复核包/实验'
H=lambda b:hashlib.sha256(b).hexdigest()
def read(f):return json.loads(f.read_text('utf-8-sig'))
def first(b):
 assert b[:3]==b'\x1f\x8b\x08' and b[3]<32
 j=10
 if b[3]&4:j+=2+int.from_bytes(b[10:12],'little')
 for mask in [8,16]:
  if b[3]&mask:j=b.index(0,j)+1
 if b[3]&2:
  assert zlib.crc32(b[:j])&65535==int.from_bytes(b[j:j+2],'little');j+=2
 return j
def search(d,p,stop):
 prefix=zlib.decompressobj(-15);hits=[];checks=geometric=complete=goodcrc=0
 n=c=0
 for length in range(4096,min(262144,stop-p)+1,4096):
  count=min(256,(stop-p-length)//4096)
  geometric+=count
 for length in range(4096,min(262144,stop-p)+1,4096):
  chunk=d[p+length-4096:p+length]
  if length==4096:chunk=chunk[first(chunk):]
  try:plain=prefix.decompress(chunk,67108865)
  except zlib.error:break
  n+=len(plain);c=zlib.crc32(plain,c)
  if n>67108864:raise RuntimeError('output cap')
  for jump in range(4096,min(1048576,stop-p-length)+1,4096):
   left=p+length+jump;checks+=1
   if prefix.eof and left!=stop:continue
   z=prefix.copy();m=n;crc=c;ok=True
   for a in range(left,stop,65536):
    try:x=z.decompress(d[a:min(stop,a+65536)],67108865-m)
    except zlib.error:ok=False;break
    m+=len(x);crc=zlib.crc32(x,crc)
    if m>67108864:raise RuntimeError('output cap')
    if z.eof and a+65536<stop:ok=False;break
   if not ok or not z.eof:continue
   footer=z.unused_data
   if not 4<=len(footer)<=7:continue
   complete+=1
   trailer=struct.pack('<II',crc,m)
   if trailer[:4]!=footer[:4]:continue
   goodcrc+=1
   if not trailer.startswith(footer):continue
   missing=trailer[len(footer):]
   stream=d[p:p+length]+d[left:stop]+missing
   h=zlib.decompressobj(31);u=h.decompress(stream)
   assert h.eof and not h.unused_data and len(u)==m
   hits.append(dict(cut=length,gap=jump,start=left,missing=len(missing),sha=H(stream),decoded=H(u)))
  if prefix.eof:break
 return dict(geometry=geometric,attempted=checks,complete=complete,crc=goodcrc,hits=hits)
def main(dst):
 assert not dst.exists()
 table=[]
 for row in read(E/'sector23.json')['rows']:
  if row['512'].get('crc_bytes')!=4:continue
  path=Path(row['image']);q=read(E/path);img=base/path.parent/Path(q['image']).name
  p=row['p'];r=next(v for v in q['entries']if v['runs'][0][0]==p)
  stop=(sum(r['runs'][-1])-1)//512*512
  with img.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as d:
   obs=search(d,p,stop)
  same=[x for x in obs['hits']if x['sha']==r['sha256']and x['decoded']==r['output_sha256']]
  exact=[x for x in same if r['runs']==[[p,x['cut']],[x['start'],stop-x['start']+x['missing']]]]
  rec=dict(image=img.name,header=p,last_unavailable=stop,reference_name=r['name'],same=len(same),exact=len(exact),**obs)
  table.append(rec);print(r['name'],obs['geometry'],obs['attempted'],obs['complete'],obs['crc'],len(obs['hits']),len(same),len(exact),flush=True)
 assert len(table)==7
 with dst.open('x',encoding='utf8')as f:json.dump(table,f,indent=1,ensure_ascii=False)
if __name__=='__main__':main(Path(sys.argv[1]))