"""Join saved scan results to volume-matched references only after both methods stop."""
import json,sys,hashlib,mmap
from pathlib import Path
from extent_scan import B,require,write,Reject,stream,ordered,zlib

def read(p):return json.loads(Path(p).read_text('utf-8-sig'))
def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def key(e):
 return (tuple(tuple(x)for x in e['runs']),e['size'],e['output_size'],e['sha256'],e['output_sha256'])
def masked(d,position):
 class Corrupt:
  def __getitem__(self,s):
   raw=d[s]
   if s.start<=position<s.stop:
    n=position-s.start
    return raw[:n]+bytes([raw[n]^1])+raw[n+1:]
   return raw
 return Corrupt()
def negative(fn):
 try:fn()
 except (Reject,zlib.error):return 1
 raise ValueError('accepted malformed record')
def grade(leaf,ino,dst,images):
 L=read(leaf);I=read(ino)
 require(L['method']=='leaf' and I['method']=='inode')
 require(L['source_sha256']==I['source_sha256']==digest(Path(__file__).with_name('extent_scan.py')))
 la={e['image']:e for e in L['images']};ia={e['image']:e for e in I['images']}
 require(set(la)==set(ia)=={p.name for p in images}and len(la)==len(images)==len(L['images'])==len(I['images']))
 out=[]
 for p in images:
  target=p.with_suffix('.inventory.json')
  ref=read(target);require(ref['image']==p.name)
  records=[e for e in ref['entries']if e['format']=='gzip'and len(e['runs'])>1 and e['size']>B]
  want={key(e) for e in records}
  require(len(records)==len(want))
  with p.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as d:
   require(hashlib.sha256(d).hexdigest()==ref['image_sha256']==ia[p.name]['image_sha256']==la[p.name]['image_sha256'])
   leafs={key(e):e for e in la[p.name]['fragmented']}
   inodes={key(e):e for e in ia[p.name]['fragmented']}
   both=want&leafs.keys()&inodes.keys()
   res=dict(image=p.name,reference_sha256=digest(target),targets=len(want),
    leaf=len(leafs.keys()&want),inode=len(inodes.keys()&want),both=len(both),
    leaf_only=len((leafs.keys()&want)-inodes.keys()),inode_only=len((inodes.keys()&want)-leafs.keys()),
    neither=len(want-leafs.keys()-inodes.keys()),leaf_outside=len(leafs.keys()-want),inode_outside=len(inodes.keys()-want))
   cases=[];neg=0
   for e in sorted(records,key=lambda e:e['runs'][0][0]):
    ident=key(e);match=leafs.get(ident);row=inodes.get(ident)
    rec=dict(start=e['runs'][0][0],segments=len(e['runs']),leaf=bool(match),inode=bool(row),depth=row['depth']if row else None)
    if match:
     offset=match['pointer_record']
     require([offset,B]in e['indirect'],'leaf address mismatch')
     rec['leaf_at']=offset
     t=d[offset:offset+B]
     require(key(stream(d,ordered(d,t),None))==ident,'reread leaf')
     neg+=negative(lambda:ordered(d,bytes(B)))
     neg+=negative(lambda:ordered(d,t[:12]+b'\1\0\0\0'+t[16:]))
    if row:
     require(key(stream(d,row['runs'],e['size']))==ident,'reread inode result')
     # Two separate synthetic checks per intact member: wrong CRC and wrong ISIZE.
     end=sum(e['runs'][-1])
     for position in (end-8,end-4):
      neg+=negative(lambda:stream(masked(d,position),row['runs'],e['size']))
    cases.append(rec)
   res['synthetic_rejections']=neg
   print(res)
   res['cases']=cases;out.append(res)
 write(dst,dict(leaf_sha256=digest(leaf),inode_sha256=digest(ino),volumes=out))
if __name__=='__main__':grade(sys.argv[1],sys.argv[2],sys.argv[3],list(map(Path,sys.argv[4:])))
