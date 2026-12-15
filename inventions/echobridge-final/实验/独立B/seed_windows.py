"""Read-only public Digital Corpora experiment. Read only selected published software-test extents."""
from pathlib import Path
import threading, time
_worker=threading.local()
import requests,json,re,zipfile,io,hashlib,zlib,struct,concurrent.futures,xml.etree.ElementTree as et
root='https://digitalcorpora.s3.amazonaws.com/corpora/drives/nps-2008-seed1/'
url=root+'seed1-redacted.raw'
P=Path(__file__).resolve().parent
def fetch(pn):
 off,n=pn
 local=P/'seed_mosaic'/str(off)
 local.parent.mkdir(exist_ok=True)
 if local.is_file() and local.stat().st_size>=n:return local.read_bytes()[:n]
 if not hasattr(_worker,'session'):_worker.session=requests.Session()
 for tries in range(4):
  try:
   with _worker.session.get(url,headers={'Range':'bytes=%d-%d'%(off,off+n-1)},stream=True,timeout=20) as r:
    assert r.status_code==206 and r.headers['Content-Range']=='bytes %d-%d/80000000000'%(off,off+n-1)
    assert r.headers['ETag']=='"4d3747b4c6b70b8348155fc0af8ccddf-9537"'
    data=r.content;assert len(data)==n
    local.write_bytes(data);return data
  except Exception as ex:
   if tries==3:raise
   time.sleep(0.5*(tries+1))
def target(x):
 row=et.fromstring(x)
 name=row.findtext('filename')
 n=int(row.findtext('filesize'))
 runs=[[int(e.attrib['img_offset']),int(e.attrib['len'])]for e in row.findall('byte_runs/run')]
 assert sum(s for p,s in runs)==n
 return dict(name=name.split('/')[-1] if name.startswith('WINDOWS') else 'Update_'+row.findtext('id')+'.zip',id=row.findtext('id'),inode=row.findtext('inode'),n=n,sha1=row.findtext('sha1'),md5=row.findtext('md5'),runs=runs)
def check(r):
 data=b''.join(fetch(w) for w in r['runs'])
 r.update(sha256=hashlib.sha256(data).hexdigest(),same=hashlib.sha1(data).hexdigest()==r['sha1'] and hashlib.md5(data).hexdigest()==r['md5'])
 if not r['same']:return
 with zipfile.ZipFile(io.BytesIO(data))as z:
  assert sum(k.file_size for k in z.filelist)<64000000
  assert z.testzip() is None
  starts=[];cur=0
  for p,n in r['runs'][:-1]:cur+=n;starts.append(cur)
  r['members']=[]
  for i,k in enumerate(z.filelist):
   a=k.header_offset+30+sum(struct.unpack_from('<HH',data,k.header_offset+26))
   b=a+k.compress_size
   if k.compress_type==8:
    dec=zlib.decompressobj(-15);out=dec.decompress(data[a:b]); assert dec.eof and len(out)==k.file_size and zlib.crc32(out)==k.CRC and not dec.unused_data
   r['members'].append(dict(i=i,start=a,stop=b,method=k.compress_type,N=k.file_size,C=k.compress_size,crc32=k.CRC,sha256=hashlib.sha256(data[a:b]).hexdigest(),cuts=[c-a for c in starts if a<c<b]))
  r['format']='ZIP'
  r['cd']=z.start_dir
if __name__=='__main__':
 xml=P/'seed1.xml'
 if not xml.exists():
  a=requests.get(root+'seed1.xml',timeout=60);a.raise_for_status();xml.write_bytes(a.content)
 s=xml.read_bytes()
 assert hashlib.sha256(s).hexdigest()=='10b40d3c52ba6636a75031a277eca9ff14d1e0d71be2256014af81e674cfbf38'
 rows=[target(x) for x in re.findall(rb'<fileobject[^>]*>.*?</fileobject>',s,re.S) if re.search(rb'<filename>(?:WINDOWS/Temp|Documents and Settings/All Users/Application Data/Symantec/LiveUpdate/Downloads)/[^<>]*[.]zip</filename>',x,re.I) and b'uncompressed_len' not in x]
 print('cases',len(rows),'parts',sum(len(r['runs'])for r in rows),flush=True)
 with concurrent.futures.ThreadPoolExecutor(6) as ex:
  for i,item in enumerate(ex.map(fetch,[w for r in rows for w in r['runs']])):
   if not i%50:print(i,flush=True)
 for r in rows:
  try:check(r)
  except (zipfile.BadZipFile,RuntimeError,ValueError,zlib.error,AssertionError)as e:r["status"]=type(e).__name__
  print(r['id'],r['n'],r['same'],len(r['runs']),[(i['C'],i['method'],len(i['cuts'])) for i in r.get('members',[])][:10])
 (P/'seed_windows.json').write_text(json.dumps(dict(xml=root+'seed1.xml',raw=url,xml_sha256=hashlib.sha256(s).hexdigest(),raw_size=80000000000,rows=rows),indent=1),'utf8')
