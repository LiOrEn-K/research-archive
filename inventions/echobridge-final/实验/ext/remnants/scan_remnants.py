"""Blind ext4 control on *visible* bytes only. Partition, not a whole device with preceding MBR.
The masked view excludes primary inode tables, not journals, archived metadata or data blocks.
"""
from pathlib import Path
import sys,mmap,hashlib,collections,struct,bisect,zlib,json
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from extent_scan import B,CAP,GZ,Reject,header,ordered,stream,write,u,require

def table_ranges(d):
 """Sorted (start,stop) byte pairs, half-open, unmerged; one per group.
 Only reads superblock and 32-byte descriptors from classic ext4 4KiB partition.
 """
 s=d[1024:2048]
 require(s[56:58]==b'\x53\xef' and u(s,24)==2 and u(s,20)==0,'geometry')
 require(not u(s,96)&(0x10|0x80) and u(s,254,2)in (0,32),'classic descriptors only')
 blocks=u(s,4);n=u(s,0);per=u(s,40);size=u(s,88,2);bpg=u(s,32)
 require(blocks*B==len(d) and 0<per<=B*8 and size>=128 and not B%size and bpg>0)
 groups=(blocks+bpg-1)//bpg
 require(groups==(n+per-1)//per and groups>0)
 nbytes=(per*size+B-1)//B*B
 ranges=[]
 for j in range(groups):
  g=d[B+j*32:B+(j+1)*32];p=u(g,8)*B
  require(p>=B+32*groups and p+nbytes<=len(d),'table out of range')
  ranges.append((p,p+nbytes))
 ranges.sort()
 require(all(q<=r for (_,q),(r,_)in zip(ranges,ranges[1:])), 'table overlap')
 return ranges

def visible_ranges(length,ranges):
 """Nonempty complement. Input ranges must be sorted and not overlap."""
 start=0
 for p,q in ranges:
  require(start<=p<q<=length,'table geometry')
  if p>start:yield start,p
  start=q
 if start<length:yield start,length

class MarkedView:
 """Integer offsets or contiguous slices. Reject any contact with unavailable bytes."""
 def __init__(self,d,ranges):
  self.d=d;self.r=list(ranges);self.visible=list(visible_ranges(len(d),self.r))
  self.ends=[q for _,q in self.r]
 def __len__(self):return len(self.d)
 def __getitem__(self,key):
  if isinstance(key,int):lo=key;hi=key+1
  else:
   require(isinstance(key,slice)and key.step in (None,1),'slice')
   lo=0 if key.start is None else key.start
   hi=len(self)if key.stop is None else key.stop
  require(0<=lo<=hi<=len(self),'read bounds')
  j=bisect.bisect_right(self.ends,lo)
  if hi>lo and j<len(self.r)and hi>self.r[j][0]:raise Reject('masked')
  return self.d[key]
 def magic_offsets(self):
  for p,stop in self.visible:
   while p<stop:
    at=self.d.find(b'\x0a\xf3',p,stop)
    if at<0:break
    yield at
    p=at+1
 def fingerprint(self):
  h=hashlib.sha256()
  for p,q in self.visible:
   h.update(struct.pack('<QQ',p,q))
   for x in range(p,q,16<<20):
    h.update(self[x:min(q,x+(16<<20))])
  return h.hexdigest()

def looks_like_inode(d,p,size):
 # Additional stronger constraint, no allocation, alignment, link or deletion assumption.
 try:t=d[p-40:p+88]
 except Reject:return False
 return (u(t,0,2)&0xf000)==0x8000 and bool(u(t,32)&0x80000) and (u(t,4)+(u(t,108)<<32))==size

def candidates(view):
 stat=collections.Counter();hits=[]
 for off in view.magic_offsets():
  stat['raw_magic']+=1
  try:
   cap=u(view[off:off+12],4,2)
   if cap==4:
    source='inline';t=view[off:off+60]
   elif cap==(B-12)//12:
    source='aligned_leaf'if off%B==0 else 'unaligned_leaf'
    t=view[off:off+B]
   else:continue
   count,depth=header(t)
   if source!='inline'and depth:source=source.replace('leaf','index')
   stat[source+'_syntax']+=1
   rr=ordered(view,t)
   if len(rr)<2:continue
   stat[source+'_multi']+=1
   if view[rr[0][0]:rr[0][0]+3]!=GZ:continue
   stat[source+'_gzip']+=1
   row=stream(view,rr,None)
   match=source=='inline' and looks_like_inode(view,off,row['size'])
   stat[source+'_strict']+=1;stat['inode_shape']+=int(match)
   hits.append(dict(origin=source,extent_header=off,depth=depth,inode_shape=match,**row))
  except Reject as ex:stat['reject_'+str(ex)]+=1
  except zlib.error:stat['gzip_error']+=1
 return dict(operations=dict(stat),hits=hits)
def run(output,images):
 require(images and len(set(i.name for i in images))==len(images))
 scores=[]
 for p in images:
  with p.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as d:
   r=table_ranges(d);v=MarkedView(d,r)
   masked=sum(q-p for p,q in r)
   require(sum(q-p for p,q in v.visible)+masked==len(d),'coverage')
   result=dict(image=p.name,bytes=len(d),masked=masked,table_ranges=r,visible_sha256=v.fingerprint(),**candidates(v))
   print(p.name,len(r),masked,result['operations'],flush=True)
   scores.append(result)
 write(output,dict(input_views=scores,sources={p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in (Path(__file__),HERE.parent/'extent_scan.py')}))
if __name__=='__main__':run(sys.argv[1],list(map(Path,sys.argv[2:])))
