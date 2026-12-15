"""Real physical seam assay. Endpoints and real prefix from a verified reference.
No paths are synthesized. Wrong routes splice real bytes at other 4 KiB boundaries.
This is a component test, not a claim of image recovery without metadata.
"""
from pathlib import Path
from graph import lib,piece
from bisect import bisect_right
import sys,json,hashlib,zlib,struct,itertools,ctypes as ct,mmap,time
P=Path(__file__).resolve().parent
I=ct.c_int64;A=ct.c_int;B=ct.c_char_p
c=lib()
loc=ct.CDLL(str(P/'locate.dll'))
loc.locate.argtypes=[B,A,ct.POINTER(I),A,ct.POINTER(I),A,B,I]
sha=lambda b:hashlib.sha256(b).hexdigest()
CAP=4194304
MAX=65536
def header(d):
 assert d[:3]==b'\x1f\x8b\x08'
 f=d[3];p=10
 if f&4:p+=2+int.from_bytes(d[p:p+2],'little')
 for bit in [8,16]:
  if f&bit:p=d.index(b'\x00',p)+1
 return p+2*bool(f&2)
def blocks(raw,cuts,total):
 m=len(cuts);n=600000
 ix=(I*(2*n))();w=ct.create_string_buffer(m*32768)
 k=loc.locate(raw,len(raw),(I*m)(*cuts),m,ix,n,w,total)
 assert k>=1 and ix[2*k+1]==total
 return ix[:2*k+2:2],ix[1:2*k+2:2],w
def group(img,L,R,sphase,ephase,hist,unit,origin,final):
 # left anchor L,R exclusive rounded out to bytes. No seam coordinates here.
 rows=[];buf=ct.create_string_buffer(CAP+1)
 l=L+unit-(L-origin)%unit;r=R-1-(R-1-origin)%unit
 for a in range(l,min(len(img),L+MAX)+1,unit):
  left=img[L:a]
  for b in range(r,max(R-MAX,0)-1,-unit):
   if a>b and R>L:continue
   d=left+img[b:R];end=len(d)*8-ephase
   n=c.part(d,len(d),sphase,end,int(final),hist,len(hist),buf,CAP+1)
   if n<0:continue
   out=buf[:n]
   w=(hist+out)[-32768:];crc=zlib.crc32(out)
   rows.append((a,b,len(d),n,w,crc))
 return rows
def assess(img,rec,src,unit,origin,cache):
 runs=rec['runs']
 if len(runs)==1:return []
 data=b''.join(img[s:s+n]for s,n in runs)
 assert sha(data)==rec['sha256']
 h=header(data);raw=data[h:-8];del data
 cuts=[(x-h)*8 for x in itertools.accumulate(n for p,n in runs[:-1])]
 bl,oy,w=blocks(raw,cuts,rec['output_size'])
 stats=[]
 for i,cut in enumerate(cuts):
  q=bisect_right(bl,cut)-1
  row=dict(image=src,name=rec['name'],inode=rec['inode'],sha256=rec['sha256'],gap=i,cut=h+cut//8,unit=unit)
  stats.append(row)
  if cut==bl[q]:
   row['status']='aligned';continue
  if (i and cuts[i-1]>bl[q])or(i+1<len(cuts)and cuts[i+1]<bl[q+1]):
   row['status']='multiple';continue
  x=sum(runs[i]);y=runs[i+1][0]
  L=x-(cut//8-bl[q]//8);R=y+((bl[q+1]+7)//8-cut//8)
  end=q+1==len(bl)-1
  if (x-origin)%4096 or(y-origin)%4096:
   row['status']='unaligned4k';continue
  if max(x-L,R-y)>MAX or oy[q+1]-oy[q]>CAP:
   row['status']='over_cap';continue
  hist=w[32768*i:32768*i+min(32768,oy[q])]
  got=group(img,L,R,bl[q]%8,-bl[q+1]%8,hist,4096,origin,end)
  ref,=[a for a in got if a[:2]==(x,y)]
  assert ref[3]==oy[q+1]-oy[q]
  ff=[a for a in got if a[2:4]==ref[2:4]]
  phys=[a for a in got if not((a[0]-origin)%unit or(a[1]-origin)%unit)]
  strict=[a for a in phys if a[2:4]==ref[2:4]]
  assert ref in strict
  row.update(status='tested',startbit=bl[q],endbit=bl[q+1],p=x,r=y,
   bit_type=(int.from_bytes(raw[bl[q]//8:bl[q]//8+2],'little')>>(bl[q]%8+1))&3,
   valid=len(got),exact=len(ff),native=len(phys),strict=len(strict),
   histories=len(set(a[4]for a in got)),exact_histories=len(set(a[4]for a in ff)),
   native_histories=len(set(a[4]for a in phys)),strict_histories=len(set(a[4]for a in strict)))
  # Subsequent common blocks must be wholly present in the *same physical run*.
  t=q+1;limit=cuts[i+1]if i+1<len(cuts)else bl[-1]
  while t+1<len(bl) and bl[t+1]<=limit and bl[t+1]-bl[q+1]<=8*1048576 and oy[t+1]-oy[q+1]<=CAP and oy[t]-oy[q+1]<320*1024:t+=1
  row['suffix']=oy[t]-oy[q+1]
  if t==q+1 or row['histories']<2:continue
  st=bl[q+1];en=bl[t];sl=raw[st//8:(en+7)//8];n=oy[t]-oy[q+1]
  wins=list(dict.fromkeys(a[4]for a in got if len(a[4])==32768))
  if ref[4] not in wins or len(wins)<2:continue
  wmap={h:i for i,h in enumerate(wins)}
  meta=dict(phase=st%8,stop=en-st//8*8,final=t==len(bl)-1,n=n,k=len(wins),truth=wmap[ref[4]],native_ix=sorted({wmap[v[4]]for v in phys if v[4]in wmap}),strict_ix=sorted({wmap[v[4]]for v in strict if v[4]in wmap}),exact_ix=sorted({wmap[v[4]]for v in ff if v[4]in wmap}))
  key=sha(sl+b''.join(wins))[:24]
  (cache/(key+'.raw')).write_bytes(sl);(cache/(key+'.w')).write_bytes(b''.join(wins))
  row.update(key=key,window=meta)
 return stats
def run(ref,cache,dst):
 j=json.loads(ref.read_text('utf-8-sig'))
 imgpath=ref.parent/Path(j['image']).name;src=ref.parent.name if 'install'in imgpath.name and imgpath.name.startswith('install')else imgpath.stem
 unit=8*j['fragment'] if j['fs']=='FFS1'else 4096
 print(src,unit,flush=True);out=[]
 with open(imgpath,'rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as img:
  assert sha(img)==j.get('sha256',j.get('image_sha256'))
  for e in j['entries']:
   assert e.get('format','gzip')=='gzip'
   out+=assess(img,e,src,unit,j['partition'],cache)
 dst.mkdir(exist_ok=True,parents=True)
 output=dst/(src+'.json');output.with_suffix('.tmp').write_text(json.dumps(out,indent=1));output.with_suffix('.tmp').replace(output)
 print(src,len(out),sum(1 for r in out if r.get('key')),flush=True)
if __name__=='__main__':
 if not __debug__:raise SystemExit('Use Python without -O.')
 cache=Path(sys.argv[1]);cache.mkdir(exist_ok=True,parents=True)
 for ref in sys.argv[3:]:run(Path(ref),cache,Path(sys.argv[2]))
