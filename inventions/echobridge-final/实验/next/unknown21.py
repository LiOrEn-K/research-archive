"""Two raw, ordinary decodes vs one streaming marker decoder. Same ordered histories, same outputs."""
from project17 import *
from pathlib import Path
new=ct.CDLL(str(P/'unknown21.dll'));new.unknown21.argtypes=proj.transfer.argtypes
def trial(raw,phase,n,ev,ref,bounds,rounds,fullsize=None,cap=16777216):
 # n and fullsize are only assertions made AFTER a call. The C++ method gets a ceiling.
 if fullsize is None:fullsize=len(raw)-8
 k=len(ev)//R;assert k==len(ref)//4;scores=[]
 for r in range(rounds):
  for m in list(range(4))[r:]+list(range(4))[:r]:
   cnt=(I*9)();vec=(U*k)()
   lo=ct.create_string_buffer(cap+8);hi=ct.create_string_buffer(cap+8)
   for x in (lo,hi,vec):ct.memset(ct.addressof(x),0x55 if r%2 else 0xaa,ct.sizeof(x))
   rc=new.unknown21(raw,len(raw),phase,cap,ct.addressof(ct.c_ubyte.from_buffer(ev)),k,m,vec,cnt,lo,hi)
   assert rc==0 and bytes(vec)==ref and tuple(cnt[7:])==(n,fullsize),(m,rc,n,fullsize,list(cnt))
   assert H(lo[:n]+hi[:n])==bounds
   for x in (lo,hi):assert x[cap:]==(b'\x55' if r%2 else b'\xaa')*8
   scores.append(dict(mode=m,turn=r,stats=list(cnt)))
 assert len({tuple(v['stats'][:2])for v in scores})==1
 return scores
def test():
 cases=[];rng=random.Random(35231)
 for n in (0,1,2,127,16383,16384,16385,32768,32769,65536,65537,141907):
  for level in (0,1,9):
   hist=[rng.randbytes(32768)for _ in range(5)]
   hist[2]=hist[1];hist[3]=bytes(32768);hist[4]=b'\xff'*32768
   msg=((hist[0][-7911:]+b'Y'*12496+bytes(range(256)))*9)[:n]
   z=zlib.compressobj(level,zlib.DEFLATED,-15,zdict=hist[0]);d=z.compress(msg)+z.flush()
   ev=bytearray();c=bytearray();vals=[]
   for w in hist:
    t=rng.getrandbits(32);ev+=struct.pack('<4I',0,0,32768,t)+w
    s=zlib.decompressobj(-15,zdict=w);x=s.decompress(d);assert s.eof and len(x)==n
    vals.append(int.from_bytes(x,'little'));c+=struct.pack('<I',zlib.crc32(x,t))
   aa=bb=vals[0]
   for x in vals[1:]:aa&=x;bb|=x
   proof=H(aa.to_bytes(n,'little')+bb.to_bytes(n,'little'))
   scores=trial(d+b"\xff"*8,0,n,ev,c,proof,2,cap=200000)
   for m in range(4):
    for sz,ds in ((n-1,d),(max(1,n),d[:-1])):
     v=(U*5)();cnt=(I*9)();a,b=ct.create_string_buffer(n+4),ct.create_string_buffer(n+4)
     rc=new.unknown21(ds,len(ds),0,sz,ct.addressof(ct.c_ubyte.from_buffer(ev)),5,m,v,cnt,a,b)
     assert rc<0,(m,n,sz,len(ds),rc)
   cases.append(dict(n=n,level=level,sha=proof,crc=H(c)))
 return cases
def main(img,qfile,folder,dst):
 q=json.loads(qfile.read_text());baseline=json.loads(qfile.with_name(qfile.stem+'_proj.json').read_text())
 items=[]
 assert not dst.exists()
 with img.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as d:
  assert H(d)==q['sha']==baseline['sha']
  for r in baseline['rows']:
   i=r['row'];tr=folder/(str(i)+'.trace');state=q['rows'][i];a=q['tails'][state['idx']]
   pos=a['a'];segment=d[pos//8:pos//8+16777216];ref=tr.with_suffix('.crc').read_bytes()
   with tr.open('rb')as g,mmap.mmap(g.fileno(),0,access=mmap.ACCESS_COPY)as ev:
    assert H(ev)==state['sha'] and H(ref)==state['stock']==r['archive_checks']
    scores=trial(segment,pos%8,a['out'],ev,ref,r['bounds'],2,fullsize=a['end']-8-pos//8)
   items.append(dict(row=i,k=r['k'],n=r['n'],scores=scores,bounds=r['bounds'],crc=H(ref)))
   print(i,r['k'],r['n'],flush=True)
 save(dst,dict(rows=items,source=q['sha'],engine=H((P/'unknown21.dll').read_bytes())))
if __name__=='__main__':
 if not __debug__:raise SystemExit('Run without -O')
 if len(sys.argv)==2:save(Path(sys.argv[1]),test())
 else:main(*map(Path,sys.argv[1:]))