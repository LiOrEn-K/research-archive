"""Strong layout-aware baseline, Python 3.12 stdlib.
Assumptions: OpenBSD little-endian FFS1 partition; direct blocks contiguous,
first indirect table follows the last direct block, double-indirect table
follows last file data block of the first level. No inode lookup.
Read-only. Scores against public sums after decoding; does not export data.
"""
from pathlib import Path
from time import perf_counter
import struct,zlib,hashlib,json,sys,re
def check(ok):
 if not ok:raise ValueError('layout outside scope')
def decode(d):
 t=perf_counter()
 offsets=[struct.unpack_from('<I',d,446+16*i+8)[0]*512 for i in range(4) if d[446+16*i+4]==0xa6]
 off,=offsets
 b,f=struct.unpack_from('<II',d,off+8192+48)
 check(512<=f<=b<=65536 and not f&(f-1) and not b&(b-1))
 def indirect(pos):
  check(pos>=off and pos+b<=len(d))
  a=struct.unpack_from('<%dI'%(b//4),d,pos)
  end=a.index(0) if 0 in a else len(a)
  check(end>0 and not any(a[end:]))
  out=[off+i*f for i in a[:end]]
  check(all(off<=x<len(d) and not (x-off)%b for x in out))
  return out
 def stream(p):
  for k in range(12):yield p+k*b
  first=indirect(p+12*b)
  yield from first
  if len(first)==b//4:
   for q in indirect(first[-1]+b):
    yield from indirect(q)
 def probe(p):
  z=zlib.decompressobj(31); digest=hashlib.sha256(); c=n=0;segments=[];seen=set()
  for q in stream(p):
   check(q not in seen and 0<=q<len(d))
   seen.add(q)
   block=d[q:q+b]; n+=len(z.decompress(block))
   check(n<=1024**3 and len(seen)<=len(d)//b+1)
   m=len(block)-len(z.unused_data);digest.update(block[:m]);c+=m
   if segments and sum(segments[-1])==q:segments[-1][1]+=m
   else:segments.append([q,m])
   if z.eof:
    return dict(start=p,size=c,output_size=n,runs=segments,sha256=digest.hexdigest())
  raise ValueError('incomplete')
 results=[];failed=[]
 for head in re.finditer(b'\x1f\x8b\x08',d):
  p=head.start()
  if p<off or (p-off)%f:continue
  try:results.append(probe(p))
  except (ValueError,zlib.error,struct.error) as ex:failed.append([p,str(ex)])
 return dict(partition=off,block=b,frag=f,results=results,failed=failed,scan_sec=perf_counter()-t)
def score(r,manifest):
 h=dict(re.findall(r'^SHA256 \(([^)]+)\) = ([0-9a-f]{64})',Path(manifest).read_text(),re.M))
 target={k:v for k,v in h.items() if k.endswith('.tgz') or k=='bsd.rd'}
 matches={}
 for e in r['results']:
  for name,val in target.items():
   if val==e['sha256']:matches.setdefault(name,[]).append(e['start'])
 r.update(matches=matches,targets=len(target))
 return r
if __name__=='__main__':
 p=Path(sys.argv[1]);raw=p.read_bytes()
 r=decode(raw)
 score(r,sys.argv[2])
 r['image_sha256']=hashlib.sha256(raw).hexdigest()
 print(json.dumps(r,indent=1))
