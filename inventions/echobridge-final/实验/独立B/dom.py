import struct,requests,zlib,re,hashlib,json,zipfile,io,concurrent.futures as cf,time,threading
from pathlib import Path
P=Path(__file__).resolve().parent
root='https://digitalcorpora.s3.amazonaws.com/corpora/drives/nps-2009-domexusers/'
url=root+'nps-2009-domexusers.redacted.E01'
size=2147474145
sess=threading.local()
def get(a,n):
 n=min(n,size-a)
 assert a>=0 and 0<n<=1048576
 if not hasattr(sess,'s'):sess.s=requests.Session()
 for j in range(3):
  try:
   with sess.s.get(url,headers={'Range':f'bytes={a}-{a+n-1}'},stream=True,timeout=16) as r:
    assert r.status_code==206 and r.headers['Content-Range']==f'bytes {a}-{a+n-1}/{size}' and r.headers['ETag']=='"f96c06ad190a47ba927c0906b6e9183f-256"'
    b=r.content;assert len(b)==n;return b
  except Exception:
   if j==2:raise
   time.sleep(.4)

from seed_windows import check as verify,target
from seed_check import data_runs,physical,u
import seed_windows as sw
def table(idx=0):
 hdr=get(0,4096)
 def section(d,p):
  typ,at,n=struct.unpack_from('<16sQQ',d,p)
  assert zlib.adler32(d[p:p+72])==u(d,p+72,4)
  return typ.rstrip(b'\x00'),at,n
 p=13
 while True:
  tag,at,n=section(hdr,p)
  if tag==b'volume':
   assert u(hdr,p+84,4)*u(hdr,p+88,4)==32768
  if tag==b'sectors':break
  p=at
 if idx:
  _,at,n=section(get(at,76),0)
  tag,at,n=section(get(at,76),0);assert tag==b'table2'
  tag,at,n=section(get(at,76),0);assert tag==b'sectors'
 b=get(at,262240);tag,end,n=section(b,0);assert tag==b'table' and n==len(b)
 count=u(b,76,4);base=u(b,84,8)
 assert zlib.adler32(b[76:96])==u(b,96,4)
 assert zlib.adler32(b[100:-4])==u(b,len(b)-4,4)
 tags=struct.unpack_from('<%dI'%count,b,100)
 starts=[base+(x&0x7fffffff)for x in tags]+[at]
 return [(starts[k],starts[k+1]-starts[k],bool(t>>31))for k,t in enumerate(tags)]
class E01:
 def __init__(self):self.rows=None
 def load(self,w):
  a,n=w
  store=P/'dom_mosaic';store.mkdir(exist_ok=True);path=store/str(a)
  if path.exists()and path.stat().st_size==n:return path.read_bytes()
  if self.rows is None:self.rows=table()+table(1)
  buf=bytearray()
  for i in range(a//32768,(a+n+32767)//32768):
   off,sz,flag=self.rows[i];z=get(off,sz)
   if flag:b=zlib.decompress(z)
   else:
    assert zlib.adler32(z[:-4])==u(z,len(z)-4,4);b=z[:-4]
   assert len(b)==32768;buf+=b
  d=buf[a%32768:a%32768+n]
  assert len(d)==n
  path.write_bytes(d);return bytes(d)
def run():
 src=E01();sw.fetch=src.load
 xml=P/'domex.xml';xmlurl=root+'nps-2009-domexusers.xml'
 if not xml.exists():
  r=requests.get(xmlurl,timeout=50);r.raise_for_status();xml.write_bytes(r.content)
 x=xml.read_bytes()
 assert hashlib.sha256(x).hexdigest()=='f48d4218562ee5f2d1d95839aff3e0d53ddf84a41150d1f5f50355f5a828cd97'
 rows=[target(a)for a in re.findall(rb'<fileobject[^>]*>.*?</fileobject>',x,re.S)if re.search(rb'<filename>(?:Program Files/[^<>]+|WINDOWS/SHELLNEW/[^<>]+)[.](?:zip|xlsx|docx|pptx|gz|jar|tgz)</filename>',a,re.I) and a.count(b'img_offset')>1 and b'uncompressed_len'not in a]
 for r in rows:r['name']='Template_'+r['id']
 mbr=src.load((0,512));base=u(mbr,454,4)*512;boot=src.load((base,512));cluster=boot[13]*u(boot,11)
 assert boot[3:11]==b'NTFS    'and cluster==4096 and boot[64]==246
 mft=src.load((base+u(boot,48,8)*cluster,1024));map0=data_runs(mft,base,cluster)['runs']
 print('base',base,'MFT',map0[:2])
 with cf.ThreadPoolExecutor(5) as t:list(t.map(src.load,[(physical(map0,int(r['inode'])*1024),1024) for r in rows]+[w for r in rows for w in r['runs']]))
 pages={}
 for r in rows:
  point=physical(map0,int(r['inode'])*1024)
  d=data_runs(src.load((point,1024)),base,cluster)
  assert d['n']==r['n'] and d['runs']==r['runs']
  r['mft']=point
  verify(r)
  print(r['id'],r['same'],len(r['runs']),[(z['i'],z['method'],z['C'],z['cuts'])for z in r.get('members',[]) if z['cuts']])
  for off,n in r['runs']:
   data=src.load((off,n));k=(off-base)//4096
   for i in range(0,n,4096):
    assert k not in pages;pages[k]=data[i:i+4096].ljust(4096,b'\x00');k+=1
 keys=sorted(pages)
 with (P/'dom.dat').open('wb')as f:
  f.write(b'ECHOPG03'+struct.pack('<I'+str(len(keys))+'Q',len(keys),*keys))
  for k in keys:f.write(pages[k])
 result=dict(xml=xmlurl,raw=url,xml_sha256=hashlib.sha256(x).hexdigest(),partition_offset=base,cluster=cluster,pool='dom.dat',pool_sha256=hashlib.sha256((P/'dom.dat').read_bytes()).hexdigest(),objects=rows)
 (P/'dom_check.json').write_text(json.dumps(result,indent=1),'utf8')
if __name__=='__main__':run()
