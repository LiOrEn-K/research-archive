"""Failure injection: skip the first MiB of user MFT records in a fresh copy only."""
import sys,hashlib,json,shutil
from pathlib import Path
import hybrid
from RELIC import mft_a
def test(src,dst,out):
 if dst.exists() or out.exists():raise FileExistsError('choose unused output paths')
 base=mft_a.scan(src)['mft']['extents'][0][0]
 start=base+16*1024
 with src.open('rb') as r,dst.open('xb') as w:
  for n in range(0,src.stat().st_size,1024*1024):
   block=bytearray(r.read(1024*1024));a=max(start,n);b=min(base+1048576,n+len(block))
   if b>a:block[a-n:b-n]=bytes(b-a)
   w.write(block)
 def h(path):
  with path.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
 obj=dict(original=h(src),damaged=h(dst),masked=[start,base+1048576],tests=[])
 for m in ('split','graph'):
  result=hybrid.join(dst,m);obj['tests'].append(result)
  print(m,[(r['type'],r['sha'][:8])for r in result['combined']],flush=True)
 with out.open('x',encoding='utf8')as f:json.dump(obj,f,indent=1)
if __name__=='__main__':test(*map(Path,sys.argv[1:4]))