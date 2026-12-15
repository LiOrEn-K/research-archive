"""Recheck 1515 surviving paths from 3 original images, with stdlib zlib.
Input is a path list, not a discovery task. No native project DLL or .trace needed."""
from partial25 import *
def run(root):
 pos=read(P/'paths.json')
 fields=read(P/'摘要/fields.json')
 verified=passed=0
 for (tag,sub,q,i,r,b),h in zip(rows(),fields,strict=True):
  slot=tag+str(i);k=r['k'];head=r['pos'];end=b['end']
  assert h['slot']==slot
  v=(P/'摘要'/(slot+'.bin')).read_bytes()
  assert h['digest']==sha(v)
  x=struct.unpack('<'+str(k*2)+'I',v)
  where=pos[slot]
  assert [u[0]for u in where]==[j for j in range(k)if x[j]%256==h['size']%256]
  if not where:continue
  with (root/sub/q['image']).open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as d:
   assert sha(d)==q['sha']
   trailer=d[end-8:end];assert trailer==struct.pack('<II',h['crc'],h['size'])
   z=zlib.decompressobj(31);old=cnt=cc=0
   for j,cut,tail in where:
    assert old<=cut and not(head<end and head+cut>tail)and head+cut!=tail and tail<end-8
    while old<cut:
     loc=min(old+262144,cut)
     part=z.decompress(d[head+old:head+loc]);old=loc
     cnt+=len(part);cc=zlib.crc32(part,cc)
    assert not z.eof and not z.unused_data
    t=z.copy();rest=t.decompress(d[tail:end-8]);size=cnt+len(rest);c=zlib.crc32(rest,cc)
    assert (size,c)==(x[j],x[k+j])
    try:
     t.decompress(trailer);ok=t.eof and not t.unused_data
    except zlib.error:ok=False
    assert ok==((size,c)==(h['size'],h['crc']))
    if size%(1<<24)==h['size']%(1<<24):print(slot,j,size,hex(c),ok,flush=True)
    verified+=1;passed+=ok
   print(slot,len(where),flush=True)
 assert (verified,passed)==(1515,3)
 print('原盘重放相符：',verified,'，完整校验通过：',passed)
if __name__=='__main__':
 run(Path(sys.argv[1])if len(sys.argv)>1 else P.parent.parent)