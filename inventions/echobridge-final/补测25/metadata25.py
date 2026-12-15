import os,sys,json,hashlib,zlib,mmap,itertools,time
from pathlib import Path as P
if not __debug__ or len(sys.argv)!=2:raise SystemExit('请给出含 21 份分区镜像的根目录，不使用 -O。')
base=P(__file__).resolve().parent.parent/'实验'
root=P(sys.argv[1])
sys.path.insert(0,str(base.parent))
import 核对 as q
c=[base/f for f in q.S.values()]+[base/'独立A/NetBSD-7.2-amd64.inventory.json']+list(base.glob('数据/*/*inventory.json'))+list(base.glob('外部E/*inventory.json'))
assert len(c)==21
def disk(p):
 d=json.loads(p.read_text('utf-8-sig'))
 f=P(d['image']) if '数据' in d['image'] else p.relative_to(base).parent/d['image']
 return d,f
import struct,collections
def sl(b,p):return struct.unpack_from('<H',b,p)[0]
def i(b,p):return struct.unpack_from('<I',b,p)[0]
def ul(b,p):return struct.unpack_from('<Q',b,p)[0]
def indirect(d,frag,base,bs,db,ib):
 def get(bno,level):
  if not bno:return
  if level:
   for j in range(base+frag*bno,base+frag*bno+bs,4):
    yield from get(i(d,j),level-1)
  else:yield base+frag*bno
 for n in db:yield base+frag*n
 for depth,n in enumerate(ib):yield from get(n,depth+1)
def meta(d,desc,ino):
 off=desc['partition']
 if desc['fs']=='FFS1':
  sb=struct.unpack_from('<2048I',d,off+8192);assert sb[343]==0x11954
  grp,j=divmod(ino,sb[46]);bs=sb[12];frag=sb[13]
  addr=off+(sb[47]*grp+sb[6]*(grp&~sb[7])+sb[4])*frag+j*128
  n=ul(d,addr+8);raw=d[addr+40:addr+100]
 else:
  assert not off
  sb=1024;assert sl(d, sb+56)==0xef53
  bs=1024<<i(d,sb+24);frag=bs
  grp,j=divmod(ino-1,i(d,sb+40));ds=max(sl(d,sb+254),32)
  gdt=bs*(1+i(d,sb+20))+grp*ds
  ib=i(d,gdt+8)+((i(d,gdt+40)<<32) if ds>=64 else 0)
  addr=ib*bs+j*sl(d,sb+88);n=i(d,addr+4)+(i(d,addr+108)<<32);raw=d[addr+40:addr+100]
  if i(d,addr+32)&0x80000:
   def ex(block):
    assert sl(block,0)==0xf30a
    for k in range(1,sl(block,2)+1):
     t=12*k
     if sl(block,6): 
      ptr=i(block,t+4)+(sl(block,t+8)<<32)
      yield from ex(d[ptr*bs:(ptr+1)*bs])
     else:
      first=i(block,t+8)+(sl(block,t+6)<<32)
      for k in range(sl(block,t+4)):yield (first+k)*bs
   return n,bs,ex(raw)
 ptrs=struct.unpack('<15I',raw)
 return n,bs,indirect(d,frag,off,bs,ptrs[:12],ptrs[12:])
out=[];allr={}
for p in c:
 d,f=disk(p)
 with (root/f).open('rb') as h,mmap.mmap(h.fileno(),0,access=mmap.ACCESS_READ) as b:
  assert hashlib.sha256(b).hexdigest()==d.get('image_sha256',d.get('sha256'))
  for e in d['entries']:
   if len(e['runs'])<2:continue
   n,bs,seq=meta(b,d,e['inode']);assert n==e['size'],(f,n,e['name'])
   runs=[]
   for pos in seq:
    L=min(n,bs)
    if runs and runs[-1][0]+runs[-1][1]==pos:runs[-1][1]+=L
    else:runs.append([pos,L])
    n-=L
    if not n:break
   assert not n and runs==e['runs'],(f,e['name'],n,runs[:15],e['runs'][:15])
   raw=hashlib.sha256();plain=hashlib.sha256();z=zlib.decompressobj(31);total=0
   for pos,length in runs:
    for loc in range(pos,pos+length,1048576):
     chunk=b[loc:min(loc+1048576,pos+length)];raw.update(chunk)
     data=z.decompress(chunk);plain.update(data);total+=len(data)
   assert z.eof and not z.unused_data and total==e['output_size'] and plain.hexdigest()==e['output_sha256'] and raw.hexdigest()==e['sha256']
   out.append((d['fs'],str(f),e['inode'],runs))
   if f.name=='Fedora-12-x86_64-Live-KDE.img':allr[str(runs[0][0])]=runs

ref=json.loads((base.parent/'补测25/metadata.json').read_text('utf8'))
assert len(allr)==20 and len(out)==534 and sorted(json.loads(json.dumps(out)))==sorted(ref)
print('分配记录、位置和两份摘要一致：',len(out),collections.Counter(r[0]for r in out))
