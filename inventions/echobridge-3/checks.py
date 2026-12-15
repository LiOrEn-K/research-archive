"""Exhaust the explicitly bounded model, not the disk. A budget failure is NOT a negative."""
import zlib,struct,random,sys,json,ctypes as ct
from pathlib import Path
from graph import DICTS,PAIRED,piece,lib
def bounded(d,N,crc,G,phase,step=512):
 L=len(d)-G
 if not(0<step<=G<len(d) and step>=64 and G%step==0 and 0<=phase<step and N<=5000000):raise ValueError('input bounds')
 cuts=range(phase,L+1,step)
 count=len(cuts)+len(cuts)*(len(cuts)-1)//2*(G//step-1)
 if count>50000 or count*(len(d)+N)>250000000:return dict(status='not exhausted')
 layouts=[];values=set();packed=set()
 def visit(v,route):
  dec=zlib.decompressobj(-15)
  try:w=dec.decompress(v,N+1)
  except zlib.error:return
  if dec.eof and not dec.unused_data and not dec.unconsumed_tail and len(w)==N and zlib.crc32(w)==crc:
   layouts.append(route);values.add(w);packed.add(v)
 for i,a in enumerate(cuts):
  visit(d[:a]+d[a+G:],[a])
  for b in cuts[i+1:]:
   for x in range(step,G,step):visit(d[:a]+d[a+x:b+x]+d[b+G:],[a,x,b])
 return dict(status='checked',count=count,locations=layouts,unpacked=len(values),compressed=len(packed))
def examples():
 def wrap(k):
  v=k*508
  return v+struct.pack('<I',zlib.crc32(v))
 def blk(tag,b):return bytes([tag])+struct.pack('<HH',len(b),len(b)^65535)+b
 first=b'\x01'+struct.pack('<HH',1019,1019^65535)+b'P'*476+wrap(b'X')+wrap(b'Y')+b'Z'*512+b'T'*31
 second=blk(0,b'P'*476)+blk(0,b'X'*507)+blk(8,b'X'*507)+b'Z'*512+blk(1,b'T'*26)
 return [(first,1019,0x03167001),(second,1009,0x58d727d9)]
def safety():
 cases=[bounded(d,n,c,1024,481)for d,n,c in examples()]
 assert [(x['unpacked'],x['compressed']) for x in cases]==[(2,2),(1,2)]
 assert bounded(b'X'*900000,100,0,512*100,481)['status']=='not exhausted'
 c=lib();assert len(set(zip(*PAIRED)))==32768 and all(a!=b for a,b in zip(*PAIRED))
 i0,i1=PAIRED;raw=(ct.c_int*65536)();assert c.build_index(i0,i1,None,32768,raw,32768)==32768 and all(raw[j*2]==j==raw[j*2+1]for j in range(32768))
 assert piece(c,bytes.fromhex('04 03 00 fc ff 61 62 63'),2,64,1,b'',10)==b'abc'
 rng=random.Random(9133);checks=0
 for i in range(64):
  D=rng.randbytes(32768)
  text=(D[-10000:-4000]+rng.randbytes(1091)+D[-200:])*(1+i%8)
  obj=zlib.compressobj(level=1+i%9,wbits=-15,zdict=D)
  data=obj.compress(text)+obj.flush();n=len(text)
  outs=[piece(c,data,0,8*len(data),1,w,n) for w in PAIRED]+[None];a=ct.create_string_buffer(outs[0],n)
  pairs=(ct.c_int*(n*2))();count=c.build_index(*outs,n,pairs,n)
  assert count>=0
  for hist in (D,rng.randbytes(32768),bytes([255])*32768,bytes(32768)):
   out_crc=c.fill_crc(a,n,hist,pairs,count)
   dec=zlib.decompressobj(-15,zdict=hist);expected=dec.decompress(data)
   assert dec.eof and a.raw==expected and zlib.crc32(expected)==out_crc
   checks+=1
 return dict(ambiguity=cases,history_checks=checks,partial_bits='passed')
if __name__=='__main__':print(json.dumps(safety(),indent=1))