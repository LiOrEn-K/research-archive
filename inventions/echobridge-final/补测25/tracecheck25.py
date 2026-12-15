from pathlib import Path as P
import json,hashlib,zlib,time
import sys
if not __debug__ or len(sys.argv)!=3:raise SystemExit('需要原盘和轨迹两个目录，且不能加 -O。')
base=P(__file__).resolve().parent.parent/'实验'
def J(p):return json.loads((base/p).read_text('utf-8-sig'))
def H(b):return hashlib.sha256(b).hexdigest()
def align(raw,meta):
 phase,final,stop=[meta[k] for k in ('phase','final','stop')]
 bits=shift=0
 def put(v,n):
  nonlocal bits,shift
  bits|=v<<shift;shift+=n
 if phase%2:
  put(4,3);put(0,5);put(0,5);put(15,4)
  for v in [16,17,18,0,8,7,9,6,10,5,11,4,12,3,13,2,14,1,15]:put(int(v in (0,1)),3)
  put(0,256);put(1,1);put(1,1);put(0,1)
 for _ in range(4):
  if shift%8==phase:break
  put(2,10)
 assert shift%8==phase
 nxt=(int.from_bytes(raw,'little') & ((1<<stop)-1))>>phase
 put(nxt,stop-phase)
 if not final:put(3,10)
 return bits.to_bytes((shift+7)//8,'little')

import mmap,struct,collections,concurrent.futures
src=base.parent/'补测25/摘要';ts=P(sys.argv[2])
expected=J(src.resolve()/'results.json')
fields={v['slot']:v for v in J(src.resolve()/'fields.json')}
actual={'groups':[],'total':{}}
def new():return {k:[0]*5 for k in ['after_size','after_crc','suffix_bytes']}
start=time.monotonic()
log=sys.stdout
for alias,dir in [('fed','独立A'),('f12','外部C'),('deb','外部E')]:
 meta=J('noisize/'+alias+'.json')
 with (P(sys.argv[1])/dir/meta['image']).open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as d:
  assert H(d)==meta['sha']
  for i,r in enumerate(meta['rows']):
   if not r['k']: continue
   slot=alias+str(i);tail=meta['tails'][r['idx']];end=tail['end'];a=tail['a']
   raw=d[a//8:end-8];trailer=d[end-8:end]
   refcrc,refsize=struct.unpack('<II',trailer)
   data=align(raw,dict(phase=a%8,final=True,stop=len(raw)*8))
   report=fields[slot];assert (refcrc,refsize)==(report['crc'],report['size'])
   cand=(ts/alias/(str(i)+'.crc')).read_bytes()
   assert len(cand)==r['k']*4 and H(cand)==r['stock']
   comp=(src/(slot+'.bin')).read_bytes()
   assert H(comp)==report['digest'] and comp[4*r['k']:]==cand
   with (ts/alias/(str(i)+'.trace')).open('rb') as g,mmap.mmap(g.fileno(),0,access=mmap.ACCESS_READ) as ev:
    assert len(ev)==r['k']*32784 and H(ev)==r['sha']
    good=[];selected=[];sz=[0]*5;crc=[0]*5
    for j in range(r['k']):
     pos=j*32784
     L=(int.from_bytes(ev[pos+8:pos+12],'little')+tail['out'])%4294967296
     word=L.to_bytes(4,'little');assert word==comp[j*4:j*4+4]
     matches=cand[j*4:j*4+4]==trailer[:4]
     if matches:good.append(j)
     if word[0]==trailer[4]:selected.append(j)
     for u in range(5):
      if word[:u]!=trailer[4:4+u]:break
      sz[u]+=1;crc[u]+=matches
    assert sz[1]==report['replayed'] and sz[4]==r['size_hits']
    assert len(good)==len(r['crc_hits'])
    row=dict(slot=slot,size_matches=sz,crc_matches=good);actual['groups'].append(row)
    assert row==expected['groups'][len(actual['groups'])-1]
    for k in [alias,'all']:
     t=actual['total'].setdefault(k,new())
     for u in range(5):
      t['after_size'][u]+=sz[u];t['after_crc'][u]+=crc[u];t['suffix_bytes'][u]+=sz[u]*tail['out']
    def replay(j):
     p=j*32784;seed=int.from_bytes(ev[p+12:p+16],'little')
     de=zlib.decompressobj(-15,zdict=ev[p+16:p+32784]);body=de.decompress(data)
     assert de.eof and len(body)==tail['out']
     assert zlib.crc32(body,seed)==int.from_bytes(cand[j*4:j*4+4],'little')
     return 1
    with concurrent.futures.ThreadPoolExecutor(3)as pool:
     n=sum(pool.map(replay,selected))
     assert n==sz[1]
    print(slot,sz,crc,'replayed',n,file=log,flush=True)
assert actual==expected
print(actual['total'],H((src/'results.json').read_bytes()),time.monotonic()-start)
