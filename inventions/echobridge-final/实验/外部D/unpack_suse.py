"""Read public LiveCD CLIC02 containers in Python; no mount. Format reference:
https://github.com/openSUSE/clicfs/blob/master/src/clicfs_common.c
"""
from get_live import *
import mmap,struct,lzma,concurrent.futures as cf
def volume(m):
 u=lambda b: int.from_bytes(b,'little')
 p=m[32768:34816];check(p[1:6]==b'CD001','ISO9660')
 start=u(p[158:162])*2048;d=m[start:start+u(p[166:170])];pos=0
 while pos<len(d):
  if not d[pos]:pos=(pos//2048+1)*2048;continue
  r=d[pos:pos+d[pos]];pos+=len(r)
  if r[33:33+r[32]].startswith(b'OPENSUSE.0;'):
   base=u(r[2:6])*2048;size=u(r[10:14]);check(0<base<base+size<=len(m))
   check(m[base:base+6]==b'CLIC02','CLIC02');slen=u(m[base+6:base+10]);check(1<=slen<=64)
   name=m[base+10:base+10+slen].decode('ascii')
   top=base+10+slen
   total,small,large,unit,preset,pages=struct.unpack_from('<6I',m,top)
   check(unit==4096 and 0<small<=large<=4096 and 0<pages<1300000)
   j=top+24+pages*4;n,nlarge=struct.unpack_from('<2I',m,j);check(0<=nlarge<=n<=total)
   entries=[struct.unpack_from('<QQ',m,j+8+16*i) for i in range(n)]
   check(all(0<k and 0<p<p+k<=size for k,p in entries))
   return dict(name=name,size=size,start=base,pages=pages,page_offset=top+24,unit=unit,total=total,n=n,nlarge=nlarge,small=small,large=large,parts=entries)
 raise ValueError('Live image not found')

def reconstruct(m,d,dest):
 import numpy as np
 nt=d['pages'];unit=d['unit'];map0=d['page_offset'];big=d['large'];small=d['small'];nl=d['nlarge']
 matrix=np.frombuffer(m[map0:map0+4*nt],dtype='<u4')
 ix=np.argsort(matrix,kind='stable');order=matrix[ix]
 check(0==int(order[0])and int(order[-1])<nt)
 other=sum(x.stat().st_size for x in root.iterdir()if x.is_file()and x!=dest)
 check(other+nt*unit<8950000000,'workspace limit')
 with dest.open('w+b')as f:
  f.truncate(nt*unit)
  with mmap.mmap(f.fileno(),nt*unit,access=mmap.ACCESS_WRITE)as out:
   views=np.ndarray((nt,unit),dtype='u1',buffer=out)
   def unpack(i):
    size,off=d['parts'][i];p=d['start']+off
    span=big if i<nl else small
    offset=(i*big if i<nl else nl*big+(i-nl)*small)
    z=lzma.LZMADecompressor(format=lzma.FORMAT_XZ,memlimit=2**28)
    data=z.decompress(m[p:p+size],max_length=span*unit+1)
    check(z.eof and not z.unused_data and z.check in (lzma.CHECK_CRC32,lzma.CHECK_CRC64,lzma.CHECK_SHA256))
    check(len(data)%unit==0 and 0<len(data)<=span*unit and (len(data)==span*unit or i==len(d['parts'])-1))
    return offset,data
   total=0;last=0
   with cf.ThreadPoolExecutor(4)as pool:
    for j in range(0,d['n'],96):
     for pos,raw in pool.map(unpack,range(j,min(j+96,d['n']))):
      check(pos==last)
      last=pos+len(raw)//unit
      hi=int(np.searchsorted(order,last))
      expected=np.frombuffer(raw,dtype='u1').reshape(-1,unit)[order[total:hi]-pos]
      views[ix[total:hi]]=expected
      check(np.array_equal(views[ix[total:hi]],expected))
      total=hi
     if j%3072==0:print('pages',total,'/',nt,flush=True)
   check(total==nt and int(order[-1])+1==last)
   del views
def run(v='11.4'):
 from get_suse import obtain
 tag,iso,base,sums,digest=obtain(v)
 name=iso.name
 raw=root/(tag+'.img')
 with iso.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as m:
  d=volume(m)
  if not raw.exists():
   t=raw.with_suffix('.img.partial')
   reconstruct(m,d,t);t.replace(raw)
  check(raw.stat().st_size==d['pages']*d['unit'])
  d.pop('parts')
 report=dict(image=raw.name,image_sha256=sha(raw,'sha256'),size=raw.stat().st_size,source=base+name,archive_sha256=digest,archive_bytes=iso.stat().st_size,archive_manifest=base+name+'.sha1',published=sums,clic=d)
 src=root/(tag+'.source.json');b=json.dumps(report,indent=1).encode()
 if src.exists():check(src.read_bytes()==b,'different image')
 else:record(src,b)
 print(raw.name,report['image_sha256'])
if __name__=='__main__':run(*sys.argv[1:])