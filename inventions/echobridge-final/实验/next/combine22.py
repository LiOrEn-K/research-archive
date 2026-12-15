"""Relative-to-end uncertainty over all supplied anchors of one head. Known benchmark only."""
from unknown21 import *
def aggregate(img,src,folder,dst):
 q=json.loads(src.read_text());v=json.loads(src.with_name(src.stem+'_proj.json').read_text())
 assert len({x['pos']for x in v['rows']})==1
 length=min(x['n']for x in v['rows'])
 A1=(1<<(8*length))-1;B1=0
 with img.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as d:
  assert H(d)==v['sha']==q['sha']
  minlen,maxlen=10**12,-1;groups=[]
  for x in v['rows']:
   i=x['row'];r=q['rows'][i];a=q['tails'][r['idx']];k=x['k'];n=x['n']
   p=a['a'];seg=d[p//8:p//8+16777216];cap=16777216
   with (folder/(str(i)+'.trace')).open('rb')as g,mmap.mmap(g.fileno(),0,access=mmap.ACCESS_COPY)as ev:
    assert H(ev)==r['sha']
    out=(U*k)();lo=ct.create_string_buffer(cap+8);hi=ct.create_string_buffer(cap+8);cnt=(I*9)()
    ct.memset(lo,0x55,len(lo));ct.memset(hi,0xaa,len(hi))
    rc=new.unknown21(seg,len(seg),p%8,cap,ct.addressof(ct.c_ubyte.from_buffer(ev)),k,0,out,cnt,lo,hi)
    assert not rc and cnt[7]==n and H(lo[:n]+hi[:n])==x['bounds']and H(bytes(out))==r['stock']
    for j in range(k):
     u=struct.unpack_from('<I',ev,j*R+8)[0]+n
     minlen=min(minlen,u);maxlen=max(maxlen,u)
    A1&=int.from_bytes(lo[n-length:n],'little')
    B1|=int.from_bytes(hi[n-length:n],'little')
    groups.append(i)
 assert A1&B1==A1
 result=dict(sha=q['sha'],groups=groups,head=v['rows'][0]['pos'],min_size=minlen,max_size=maxlen,overlap=length,fixed=(A1^B1).to_bytes(length,'little').count(0),fixed_bits=8*length-(A1^B1).bit_count(),digest=H(A1.to_bytes(length,'little')+B1.to_bytes(length,'little')))
 print(result)
 assert not dst.exists();save(dst,result)
if __name__=='__main__':
 if not __debug__:raise SystemExit('Run without -O')
 aggregate(*map(Path,sys.argv[1:]))