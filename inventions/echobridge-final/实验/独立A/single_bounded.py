"""Exploratory no-inode single-gap CRC control. Fedora 11 official ext4 volume only.
Only tries aligned cuts up to 64 KiB, forward gaps up to 4 MiB and suffixes up to 256 KiB.
The first strict CRC+ISIZE success is kept. A SHA-256 reference is opened only after all decisions.
"""
from blind_controls import ROOT,MEDIA,geometry,decode,check,publish,CAP
import hashlib,mmap,zlib,json
def cuts(b,start,geom):
 _,unit,_=geom
 z=zlib.decompressobj(31)
 for pos in range(start,min(len(b),start+65536),unit):
  try:z.decompress(b[pos:pos+unit])
  except zlib.error:return
  if z.eof:return
  yield pos+unit,z
def seek(b,start,geom,maxjump):
 _,unit,_=geom
 attempts=0;prefixes=0;consumed=0
 for cut,zc in cuts(b,start,geom):
  prefixes+=1
  for to in range(cut+unit,min(len(b),cut+maxjump+1),unit):
   attempts+=1
   z=zc.copy()
   try:
    for j in range(to,min(to+262144,len(b)),unit):
     raw=b[j:j+unit];consumed+=len(raw);z.decompress(raw)
     if z.eof:
      length=j+len(raw)-len(z.unused_data)-to
      archive=b[start:cut]+b[to:to+length]
      data=zlib.decompress(archive,31)
      return dict(attempts=attempts,prefixes=prefixes,offered=consumed,cut=cut,jump=to-cut,size=len(archive),sha256=hashlib.sha256(archive).hexdigest(),output_sha256=hashlib.sha256(data).hexdigest(),output_size=len(data))
   except zlib.error:pass
 return dict(attempts=attempts,prefixes=prefixes,offered=consumed)
def scan(b,geom):
 pos=0;heads=0;failed=[]
 while True:
  p=b.find(b'\x1f\x8b\x08',pos)
  if p<0:break
  pos=p+3
  if p%geom[2]:continue
  heads+=1
  try:decode(b,p,geom,'linear')
  except (ValueError,zlib.error):failed.append(p)
 print('aligned',heads,'linear failures',len(failed),flush=True)
 results={}
 for mb in [1,4]:
  results[mb]={p:seek(b,p,geom,mb<<20)for p in failed}
  print(mb,'success',sum('sha256'in x for x in results[mb].values()),flush=True)
 return heads,results
def main():
 with (ROOT/MEDIA['F']).open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as b:
  digest=hashlib.sha256(b).hexdigest();heads,results=scan(b,geometry(b,'F'))
 truth,=[d for d in json.loads((ROOT/'A_reference.json').read_bytes())if d['image_sha256']==digest]
 targets={r['runs'][0][0]:r for r in truth['entries']}
 out={}
 for mb,rows in results.items():
  check(set(rows)==set(targets),'unexpected linear failures')
  wrong=[];ok=[]
  for p,x in rows.items():
   r=targets[p]
   if 'sha256'not in x:continue
   if all(r[k]==x[k]for k in ['size','sha256','output_size','output_sha256']):ok.append(r['id'])
   else:wrong.append(r['id'])
  out[mb]=dict(max_prefix=65536,max_suffix=262144,aligned_heads=heads,linear_failures=len(rows),jump_limit_bytes=mb<<20,exact=len(ok),failed=len(rows)-len(ok),wrong=wrong,attempts=sum(x['attempts']for x in rows.values()),candidate_bytes_offered=sum(x['offered']for x in rows.values()),by_id={targets[p]['id']:x for p,x in rows.items()})
  print({k:v for k,v in out[mb].items()if k!='by_id'},flush=True)
 publish('A_single_bounded.json',out)
if __name__=='__main__':main()
