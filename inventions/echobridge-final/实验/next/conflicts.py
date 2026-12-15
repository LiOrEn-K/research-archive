"""Find *natural* candidate collisions. Inspect only repeated CRC buckets with more
than one possible output length. Deliberately do not fabricate any check word."""
from erasure import *
from collections import defaultdict
def run(img,src,folder,dst):
 q=json.loads(src.read_text());res=[]
 with img.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as d:
  assert H(d)==q['sha']
  for i,e in enumerate(q['rows']):
   if not e['k']:continue
   b=q['tails'][e['idx']];p=e['pos'];end=b['end'];n=b['out']
   expected=struct.unpack_from('<I',d,end-8)[0]
   idx=folder/(str(i)+'.crc');values=idx.read_bytes();assert H(values)==e['stock']
   with idx.with_suffix('.trace').open('rb')as u,mmap.mmap(u.fileno(),0,access=mmap.ACCESS_READ)as ev:
    assert H(ev)==e['sha']
    seen=defaultdict(list)
    for j,(v,)in enumerate(struct.iter_unpack('<I',values)):
     cut,off,m,c=struct.unpack_from('<4I',ev,j*R)
     seen[v].append((j,m+n,cut,e['origin']+off))
    chosen=[]
    for v,events in seen.items():
     if len({a[1]for a in events})==1:continue
     verified=[]
     for j,length,cut,left in events:
      segment=d[p:p+cut]+d[left:end-8]
      z=zlib.decompressobj(-15);o=z.decompress(segment[header(segment):],268435457)
      assert z.eof and len(o)==length and not z.unused_data and not z.unconsumed_tail and zlib.crc32(o)==v
      verified.append(dict(index=j,n=length,cut=cut,to=left,sha=H(o)))
     chosen.append(dict(crc='%08x'%v,is_target=v==expected,proof=verified))
    res.append(dict(row=i,k=e['k'],target='%08x'%expected,distinct=len(seen),target_count=len(seen.get(expected,[])),collisions=sum(len(g)>1 for g in seen.values()),multiple_sizes=chosen))
 assert not dst.exists()
 save(dst,dict(sha=q['sha'],rows=res))
 print(len(res),sum(len(x['multiple_sizes'])for x in res))
if __name__=='__main__':
 if not __debug__:raise SystemExit('Run without -O')
 run(*map(Path,sys.argv[1:]))