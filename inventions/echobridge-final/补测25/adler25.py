"""An independent all-zero/all-one baseline via Python zlib. All three true
anchors in this dataset have even bit offsets. Empty fixed blocks preserve history."""
from partial25 import *
def align(raw,phase):
 assert phase in [0,2,4,6]
 value=int.from_bytes(raw,'little')>>phase
 for i in range(phase//2):value=(value<<10)|2
 return value.to_bytes(len(raw)+phase//2,'little')
def run(root,traces,dst):
 assert not dst.exists()
 out=[]
 for name,sub,q,i,r,b in rows():
  if not r['crc_hits']:continue
  j=read(E/'noisize'/(name+'_proj.json'))
  ref=next(u for u in j['rows']if u['row']==i)
  comp=next(u for u in read(E/'noisize'/(name+'_erase.json'))['rows']if u['row']==i)
  pos=b['a'];n=b['out'];end=b['end']
  tr=traces/name/(str(i)+'.trace')
  with (root/sub/q['image']).open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as d,tr.open('rb')as g,mmap.mmap(g.fileno(),0,access=mmap.ACCESS_READ)as ev:
   assert sha(ev)==r['sha']and sha(d)==q['sha'] and len(ev)==r['k']*32784
   data=align(d[pos//8:end-8],pos%8)
   def dec(w):
    z=zlib.decompressobj(-15,zdict=w);s=z.decompress(data)
    assert z.eof and len(s)==n and not z.unused_data and not z.unconsumed_tail
    return s
   aa=dec(bytes(32768));bb=dec(b'\xff'*32768)
   baseline=n-((int.from_bytes(aa,'little')^int.from_bytes(bb,'little')).bit_count()//8)
   assert baseline==comp['adler']==sum(x==y for x,y in zip(aa,bb))
   # Use a different code: swap one high value with 255 on diagonal entries.
   a=dec(bytes(range(256))*128)
   b2=dec(bytes(h if h!=p else 255 for h in range(128)for p in range(256)))
   used=sorted({x+256*(y if y<255 else x)for x,y in zip(a,b2)if x!=y})
   assert len(used)==ref['metrics'][0][1] and max(used)<32768
   wset={ev[x+16:x+32784] for x in range(0,len(ev),32784)}
   refs={bytes(w[u]for u in used) for w in wset}
   assert len(wset)==read(E/'noisize'/(name+'_dedup.json'))['control']['classes']
   bottom=(1<<262144)-1;top=0
   for w in wset:
    y=int.from_bytes(w,'little')
    bottom&=y;top|=y
   lo=dec(bottom.to_bytes(32768,'little'));hi=dec(top.to_bytes(32768,'little'))
   assert sha(lo+hi)==ref['bounds']
   extra=sum(x==y for x,y in zip(lo,hi))-baseline
   bits=(n-baseline)*8-(int.from_bytes(lo,'little')^int.from_bytes(hi,'little')).bit_count()
   assert (extra,bits)==(comp['gain_bytes'],comp['gain_bits'])
   out.append(dict(name=name,row=i,n=n,all=r['k'],used=len(used),full=len(wset),subset=len(refs),baseline=baseline,bounds=sha(lo+hi),adler_sha=sha(aa+bb),new_bytes=extra,new_bits=bits))
   print(out[-1],flush=True)
   del wset,refs
 assert len(out)==3
 save(dst,out)
if __name__=='__main__':run(*map(Path,sys.argv[1:]))
