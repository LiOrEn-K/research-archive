"""Post-hoc de-duplication check. Distinctness uses exact comparisons even on hash collisions.
Tally on nonempty rows of a completed trace. Uses only trace file and its disk, not inode paths."""
from project17 import *
def count(path):
 size=path.stat().st_size
 assert size%R==0
 seen={};distinct=0;histcounts=[];prefix=set();lens=set()
 with path.open('rb')as g,mmap.mmap(g.fileno(),0,access=mmap.ACCESS_READ)as ev:
  for i in range(0,size,R):
   cut,off,n,c=struct.unpack_from('<4I',ev,i);prefix.add(c);lens.add(n)
   w=ev[i+16:i+R]
   h=hashlib.sha256(w).digest()
   match=seen.setdefault(h,[])
   for j,entry in match:
    if w==ev[j+16:j+R]:
     histcounts[entry]+=1;break
   else:
    match.append((i,len(histcounts)));histcounts.append(1);distinct+=1
 return dict(k=size//R,distinct=distinct,largest=max(histcounts),prefix_crc=len(prefix),output_lengths=len(lens))
if __name__=='__main__':
 if not __debug__:raise SystemExit('Run without -O')
 t=time.monotonic()
 listing=[]
 for f in map(Path,sys.argv[2:]):
  s=count(f);s.update(file=f.stem,family=f.parent.name)
  listing.append(s);print(s,flush=True)
 save(Path(sys.argv[1]),listing)