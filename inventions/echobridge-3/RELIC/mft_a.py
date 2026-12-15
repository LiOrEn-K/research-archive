"""Read-only NTFS MFT baseline for RELIC v1.0, no ground-truth input.
Only uncompressed, non-sparse, unnamed, single-attribute, nonresident $DATA.
Written for this image's 512 B sectors, 1 KiB records and MBR partition 1.
"""
from pathlib import Path
import hashlib,mmap,struct,io,zipfile,json,zlib,sys
p=Path(__file__).resolve().parent
def u(b,x,w=2,sign=False):return int.from_bytes(b[x:x+w],'little',signed=sign)
def need(ok):
 if not ok: raise ValueError('inconsistent/unsupported')
def attributes(rec):
 r=bytearray(rec)
 need(r[:4]==b'FILE' and u(r,6)==3 and u(r,28,4)==1024 and u(r,32,8)==0)
 usa=u(r,4);need(usa+6<=len(r))
 for i in (1,2):
  tail=512*i-2;need(u(r,tail)==u(r,usa))
  r[tail:tail+2]=r[usa+2*i:usa+2*i+2]
 limit=u(r,24,4);at=u(r,20)
 need(48<=at<limit<=1024)
 items=[]
 while at<limit and u(r,at,4)!=0xffffffff:
  n=u(r,at+4,4);need(24<=n<=limit-at and not n%8)
  items.append((u(r,at,4),at,r[at:at+n]))
  at+=n
 need(at+4<=limit and u(r,at,4)==0xffffffff)
 return items
def get_data(rec,pos,base,cluster,limit):
 items=attributes(rec)
 attrs=[(s,a) for t,s,a in items if t==128 and a[9]==0]
 need(len(attrs)==1)
 off,a=attrs[0]
 need(a[8]==1 and len(a)>=64 and u(a,12)==0 and u(a,16,8)==0)
 n=u(a,48,8);need(0<n==u(a,56,8)<=32000000)
 start=k=u(a,32);need(64<=k<len(a))
 last=0;runs=[];offsets=[]
 while k<len(a) and a[k]:
  width=a[k]&15;shift=a[k]>>4
  end=k+1+width+shift
  need(0<width<=8 and 0<shift<=8 and end<=len(a))
  count=u(a,k+1,width);delta=u(a,k+1+width,shift,True)
  last+=delta;physical=base+last*cluster
  need(last>0 and count and physical+count*cluster<=limit)
  runs.append([physical,count*cluster]);offsets.append([pos+off+k,pos+off+end])
  k=end
 need(k<len(a) and sum(r[1] for r in runs)==u(a,40,8)==(u(a,24,8)+1)*cluster)
 need(0<=u(a,40,8)-n<cluster)
 if any(x[0]+x[1]>y[0] for x,y in zip(sorted(runs),sorted(runs)[1:])):raise ValueError("overlap")
 names=[]
 for t,s,a in items:
  if t==48 and not a[8]:
   d=a[u(a,20):]
   if len(d)>=66:names.append(d[66:66+2*d[64]].decode('utf-16-le',errors='replace'))
 return dict(record=u(rec,44,4),offset=pos,in_use=bool(u(rec,22)&1),size=n,names=names,extents=runs,pair_offsets=offsets,runlist=[pos+off+start,pos+off+k])
def validate(data):
 # Reject stale MFT records that happen to cover a shorter valid ZIP.
 k=data.rfind(b'PK\x05\x06',max(0,len(data)-65557))
 need(k>=0 and k+22+u(data,k+20)==len(data) and u(data,k+12,4)+u(data,k+16,4)==k)
 need(u(data,k+4,4)==0 and u(data,k+8)==u(data,k+10))
 
 with zipfile.ZipFile(io.BytesIO(data)) as z:
  need(0<len(z.infolist())<=2000 and sum(i.file_size for i in z.infolist())<60000000 and all(not i.flag_bits&1 and i.compress_type in (0,8) for i in z.infolist()))
  need(z.testzip() is None)
  return len(z.infolist())
def scan(path):
 found=[];attempts=[];count=0
 with path.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as d:
  base=u(d,454,4)*512;limit=base+u(d,458,4)*512;need(limit<=len(d))
  boot=d[base:base+512]
  need(boot[3:11]==b'NTFS    ' and u(boot,11)==512 and boot[64]==246)
  cluster=512*boot[13];mft=base+cluster*u(boot,48,8)
  meta=get_data(d[mft:mft+1024],mft,base,cluster,limit)
  need(meta['record']==0)
  for pos,length in meta['extents']:
   for s in range(pos,pos+length,1024):
    record=d[s:s+1024]
    if record[:4]!=b'FILE' or u(record,22)&2:continue
    try:row=get_data(record,s,base,cluster,limit)
    except ValueError:continue
    count+=1
    first=row['extents'][0][0]
    if d[first:first+4]!=b'PK\x03\x04':continue
    data=b''.join(d[q:q+n] for q,n in row['extents'])[:row['size']]
    row['sha256']=hashlib.sha256(data).hexdigest()
    try:row['members']=validate(data)
    except (ValueError,zipfile.BadZipFile,EOFError,OSError,RuntimeError,zlib.error,UnicodeError,struct.error): attempts.append(row);continue
    found.append(row)
 return dict(mft=meta,parsed=count,archives=found,rejected=attempts)
if __name__=='__main__':
 src=Path(sys.argv[1]) if len(sys.argv)>1 else p/'ntfs-fragmented.vhd'
 result=scan(src)
 out=Path(sys.argv[2]) if len(sys.argv)>2 else p/'mft_a.json'
 tmp=out.with_suffix('.tmp');tmp.write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf8');tmp.replace(out)
 print('Parsed',result['parsed'],'valid',len(result['archives']),'rejected',len(result['rejected']))
 for a in result['archives']:print(a['record'],a['names'],a['members'],len(a['extents']),a['sha256'][:12])