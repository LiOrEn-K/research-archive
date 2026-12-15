"""Regression: fixed DEFLATE, repeated access to the very same physical page.
No test in this file counts as a genuine disk failure."""
import sys,struct,zlib,json,hashlib
from pathlib import Path
P=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path[:0]=[str(P/'next'),str(P/'边界7')]
import audit_two,batch14,defer
G=4096
def bits(s):
 assert len(s)%8==0
 return bytes(int(s[i:i+8][::-1],2)for i in range(0,len(s),8))
def L(x):return bits(f'{x+48:08b}')
def stream(pair):
 first=b'\x1f\x8b\x08'+bytes(7)+bits('110'+'110010000'*5)+L(65)*(G-16)+L(66)*G+L(67)*G
 raw=bytes([144])*5+b'A'*(G-16)+b'B'*G+b'C'*G
 if pair is None:
  middle=L(68)*64+bits('0000001'+'11010'+f'{9000-8193:012b}'[::-1])+L(69)*(G-67)
  raw+=b'D'*64;raw+=raw[-9000:-8997]+b'E'*(G-67)
 else:
  x=4208+pair[0];y=8308+pair[1]
  middle=L(68)*123+bits('0000001'+'11000'+f'{x-4097:011b}'[::-1]+'110010000'+'0000001'+'11010'+f'{y-8193:012b}'[::-1])+L(69)*(G-130)
  raw+=b'D'*123;raw+=raw[-x:-x+3]+bytes([144]);raw+=raw[-y:-y+3]+b'E'*(G-130)
 suffix=b'\0'+struct.pack('<II',zlib.crc32(raw),len(raw))
 return first+L(70)*G+middle+L(71)*G+suffix
def run():
 out=[];lm=(3*G,3*G,G,G,9)
 for pair,expected in [(None,(1,1,1,1)),((0,0),(1,1,0,1)),((0,1),(1,1,1,1)),((1,0),(1,1,0,1)),((1,1),(2,2,0,1))]:
  b=stream(pair)
  for broken in (False,True):
   data=b if not broken else b[:-8]+bytes([b[-8]^1])+b[-7:]
   std,geo=audit_two.oracle(data,*lm)
   assert geo==6 and len(std)==(0 if broken else 1)
   case=dict(pair=pair,corrupt=broken,sha256=hashlib.sha256(data).hexdigest(),geo=geo,hits=len(std),methods={})
   for engine,modes in [(defer,(2,8,10,11)),(batch14,(2,8,10,11,12,13,14))]:
    rows={}
    for v in modes:
     r=engine.test(data,*lm,v,512)
     assert sorted(audit_two.compact(q)for q in r['hits'])==std
     keys=('paused','resumed','blocked','completed_after_pause')
     rows[v]={k:r['metrics'][k]for k in (*keys,'hop_tokens','tried')}
     if v in (10,11):assert tuple(rows[v][k]for k in keys)==expected
    assert rows[10]['hop_tokens']>rows[11]['hop_tokens']
    if engine==batch14:assert rows[11]['hop_tokens']==rows[13]['hop_tokens']==rows[14]['hop_tokens']
    case['methods'][engine.__name__]=rows
   out.append(case)
 return out
if __name__=='__main__':
 if not __debug__:raise SystemExit('Run without -O')
 print(json.dumps(run(),separators=(',',':')))