"""Post-search corruption test. Build each candidate up to, but NOT including, ISIZE.
Not a new blind test. No source image is written and no software is extracted.
For each nonempty group derive the constant-pair count from the number of history-origin bytes.
"""
from trace17 import *
def header(b):
 assert b[:3]==b'\x1f\x8b\x08'and b[3]<32
 f=b[3];p=10
 if f&4:p+=2+struct.unpack_from('<H',b,p)[0]
 for bit in [8,16]:
  if f&bit:p=b.index(0,p)+1
 if f&2:
  assert zlib.crc32(b[:p])&65535==int.from_bytes(b[p:p+2],'little')
  p+=2
 return p
def check(b):
 try:
  o=zlib.decompressobj(31);s=o.decompress(b,268435457)
  return o.eof and not o.unused_data and not o.unconsumed_tail and len(s)<=268435456
 except zlib.error:return False
def ordinary(supplied):
 p=header(supplied);raw=supplied[p:-4]
 g=zlib.decompressobj(-15);data=g.decompress(raw,268435457)
 assert g.eof and not g.unused_data and not g.unconsumed_tail and len(data)<=268435456
 c=struct.unpack_from('<I',supplied,len(supplied)-4)[0];assert zlib.crc32(data)==c
 fixed=supplied+struct.pack('<I',len(data)&0xffffffff)
 assert check(fixed)
 # Wrong length/torn output or a CRC bit flip cannot pass this known sample.
 negative=[not check(v)for v in [supplied,fixed[:-4]+bytes(4),fixed[:-4]+b'\xff'*4,fixed[:-8]+bytes([fixed[-8]^1])+fixed[-7:]]]
 assert all(negative)
 return dict(header=p,size=len(fixed),n=len(data),compressed=H(fixed),output=H(data),negative=negative)
def main(img,src,folder,dst):
 q=json.loads(src.read_text());v=json.loads(src.with_name(src.stem+'_proj.json').read_text())
 rows=[]
 with img.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as d:
  assert H(d)==q['sha']==v['sha']
  for x in v['rows']:
   i=x['row'];e=q['rows'][i];b=q['tails'][e['idx']];p=e['pos'];end=b['end']
   # Directly measured full-vector CRC values were produced before comparing the footer.
   values=(folder/(str(i)+'.crc')).read_bytes()
   assert H(values)==e['stock'] and len(values)==4*e['k']
   expected=struct.unpack_from('<I',d,end-8)[0]
   ids=[];bad=[]
   for j,(c,)in enumerate(struct.iter_unpack('<I',values)):
    if c==expected:ids.append(j)
    if c==expected^1:bad.append(j)
   hits=[]
   with (folder/(str(i)+'.trace')).open('rb')as t:
    for j in ids:
     t.seek(j*R);cut,off,prior,c=struct.unpack('<4I',t.read(16))
     start=e['origin']+off
     supplied=d[p:p+cut]+d[start:end-4]
     ans=ordinary(supplied)
     # The next byte range is read only for grading.
     assert ans['compressed']==H(d[p:p+cut]+d[start:end])
     hits.append(dict(j=j,physical=[[p,cut],[start,end-start]],**ans))
   assert len(ids)==len(e['crc_hits'])
   plain=x['n']-x['metrics'][0][0];partial=x['variable']*8-x['variable_bits']
   rows.append(dict(row=i,k=e['k'],head=p,n=x['n'],hits=hits,flip=len(bad),adler=plain,fixed=x['fixed'],gain_bytes=x['fixed']-plain,gain_bits=(x['fixed']-plain)*8+partial))
 assert not dst.exists()
 save(dst,dict(image=q['image'],sha=q['sha'],rows=rows))
 print(len(rows),sum(len(r['hits'])for r in rows),sum(r['flip']for r in rows))
if __name__=='__main__':
 if not __debug__:raise SystemExit('Run without -O')
 main(*map(Path,sys.argv[1:]))