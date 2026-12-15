"""Validate raw extent lists via NTFS update sequence and run lists. Do not read user records."""
import seed_windows as s,struct,sys,concurrent.futures as futures,json
from pathlib import Path
def u(b,x,w=2,signed=False):return int.from_bytes(b[x:x+w],'little',signed=signed)
def data_runs(rec,base,cluster):
 assert rec[:4]==b'FILE' and u(rec,6)==3 and len(rec)==1024
 arr=bytearray(rec);usa=u(arr,4);assert usa+6<100
 for i in (1,2):
  x=512*i-2
  assert arr[x:x+2]==arr[usa:usa+2]
  arr[x:x+2]=arr[usa+2*i:usa+2*i+2]
 p=u(arr,20)
 while p<1024 and u(arr,p,4)!=0xffffffff:
  n=u(arr,p+4,4);assert 16<=n<=1024-p
  if u(arr,p,4)==128 and arr[p+9]==0:
   assert arr[p+8]==1 and u(arr,p+12)==0 and u(arr,p+16,8)==0
   actual=remaining=u(arr,p+48,8);i=p+u(arr,p+32)
   acc=0;out=[]
   while i<p+n and arr[i]:
    a,b=arr[i]&15,arr[i]>>4
    assert 0<a<=8 and 0<b<=8
    cnt=u(arr,i+1,a);acc+=u(arr,i+a+1,b,True);i+=1+a+b
    size=min(cnt*cluster,remaining)
    assert size>0 and acc>0
    out.append([base+cluster*acc,size]);remaining-=size
   assert not remaining
   return dict(n=actual,runs=out)
  p+=n
 raise ValueError('missing data')
def physical(runs,at):
 for off,n in runs:
  if at<n:return off+at
  at-=n
 raise ValueError
def run():
 mbr=s.fetch((0,512));base=u(mbr,454,4)*512;boot=s.fetch((base,512))
 cluster=u(boot,11)*boot[13];assert base==32256 and cluster==4096 and boot[3:11]==b'NTFS    'and boot[64]==246
 mft=s.fetch((base+u(boot,48,8)*cluster,1024))
 rr=data_runs(mft,base,cluster)['runs']
 entries=json.loads(Path('seed_windows.json').read_text())['rows']
 def check(r):
  inode=int(r['inode'])
  pos=physical(rr,inode*1024)
  record=s.fetch((pos,1024))
  data=data_runs(record,base,cluster)
  assert data['n']==r['n'] and data['runs']==r['runs']
  return dict(physical_MFT=pos,live=bool(u(record,22)&1),id=r['id'],type=r.get('format','other'),n=r['n'],sha256=r['sha256'],runs=r['runs'],dfxml_content_md5_sha1=r['same'])
 with futures.ThreadPoolExecutor(5)as pool:checks=list(pool.map(check,entries))
 print('MFT records confirmed',len(checks))
 pages={}
 for r in entries:
  for address,n in r['runs']:
   assert (address-base)%cluster==0
   raw=s.fetch((address,n));k=(address-base)//cluster
   for i in range(0,n,cluster):
    assert k not in pages
    pages[k]=raw[i:i+cluster].ljust(cluster,b'\x00');k+=1
  raw=b''.join(s.fetch(w)for w in r['runs'])
  if raw.startswith(b'Rar!'):r['magic']='RAR'
  elif raw.startswith(b'PK'):r['magic']='PK'
  else:r['magic']='other'
 with Path('seed.dat').open('wb') as fp:
  keys=sorted(pages)
  fp.write(b'ECHOPG03'+struct.pack('<I'+str(len(keys))+'Q',len(keys),*keys))
  for k in keys:fp.write(pages[k])
 out=dict(pool='seed.dat',pool_sha256=s.hashlib.sha256(Path('seed.dat').read_bytes()).hexdigest(),source=s.url,partition_offset=base,cluster=cluster,objects=entries,independent_mft=checks)
 Path('seed_check.json').write_text(json.dumps(out,indent=1),'utf8')
if __name__=='__main__':run()
