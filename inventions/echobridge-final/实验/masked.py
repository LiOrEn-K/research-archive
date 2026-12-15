"""Read-only public ext4 partition tests: create one zero-masked copy at a time.
The missing table ranges are a deliberate experiment, not damage observed in the field.
Usage: python masked.py image.img output_dir [fast|plain]. No inventory as input.
"""
import sys,hashlib,json,tempfile,mmap,time,subprocess
from pathlib import Path
P=Path(__file__).resolve().parent
sys.path.insert(0,str(P/'next'));sys.path.insert(0,str(P/'ext'/'remnants'))
from scan_remnants import table_ranges
import seek,phase,bidirect
def prepare(src,dst):
 with src.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as d:
  spans=table_ranges(d);pos=0
  with dst.open('xb')as out:
   for p,q in [*spans,(len(d),len(d))]:
    assert p>=pos
    for x in range(pos,p,1048576):out.write(d[x:min(x+1048576,p)])
    out.seek(q);pos=q
   out.truncate(len(d))
  return dict(original=seek.H(d),image=src.name,masks=spans,bytes=sum(q-p for p,q in spans))
def work(src,root,method):
 root.mkdir(parents=True,exist_ok=True)
 with tempfile.TemporaryDirectory(dir=root)as w:
  w=Path(w);dst=w/'masked.img';t=time.perf_counter()
  record=prepare(src,dst)
  with open(dst,'rb')as f:record['masked']=hashlib.file_digest(f,'sha256').hexdigest()
  record['preparation_s']=time.perf_counter()-t
  seek.save(root/(method+'_view.json'),record)
  t=time.perf_counter()
  seek.run(dst,root/(method+'.json'),'0'if method=='plain'else'3',16777216)
  record['single_s']=time.perf_counter()-t
  if method=='fast':
   t=time.perf_counter()
   phase.run2(dst,root/'fast.json',root/'double.json','0')
   record['double_s']=time.perf_counter()-t
   t=time.perf_counter()
   idx=w/'masked.hits'
   with idx.open('xb')as f:subprocess.run([str(P/'chain.exe'),dst.name],cwd=w,stdout=f,check=True)
   record['bitscan_s']=time.perf_counter()-t
   t=time.perf_counter();bidirect.main(dst,root/'fast.json',idx,root/'long.json')
   record['bridge_s_both']=time.perf_counter()-t
  seek.save(root/(method+'_view.json'),record)
if __name__=='__main__':
 if not __debug__:raise SystemExit('Use Python without -O.')
 method=sys.argv[3]if len(sys.argv)>3 else 'fast'
 assert method in ('fast','plain')
 work(Path(sys.argv[1]),Path(sys.argv[2]).resolve(),method)
