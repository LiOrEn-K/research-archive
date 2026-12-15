"""Work in RAM after filtering by surviving length octets. Compare one-thread
CRC-only paths vs projection with additional bit bounds; no end-to-end timing."""
from partial25 import *
sys.path.insert(0,str(E/'next'))
import unknown21 as t,cost19 as c,ctypes as ct,time,statistics as st
def run(root,traces,dst):
 assert not dst.exists()
 out=[];checked=set()
 for name,sub,q,i,row,b in rows():
  tr=traces/name/(str(i)+'.trace');v=tr.with_suffix('.crc').read_bytes()
  assert sha(v)==row['stock'] and len(v)==row['k']*4
  end=b['end'];n=b['out'];p=b['a'];slot=name+str(i)
  with (root/sub/q['image']).open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as d,tr.open('rb')as g,mmap.mmap(g.fileno(),0,access=mmap.ACCESS_READ)as ev:
   if name not in checked:assert sha(d)==q['sha'];checked.add(name)
   assert sha(ev)==row['sha']and len(ev)==row['k']*t.R
   raw=d[p//8:end-8];phase=p%8
   _,x=struct.unpack_from('<II',d,end-8)
   idx=[(j,struct.unpack_from('<I',ev,j*t.R+8)[0]+n)for j in range(row['k'])]
   for cut in [1,2,3]:
    ids=[j for j,s in idx if not((s^x)&((1<<(8*cut))-1))]
    k=len(ids)
    if not k:continue
    a=bytearray().join(ev[j*t.R:(j+1)*t.R]for j in ids)
    vec=b''.join(v[j*4:j*4+4]for j in ids);plain=bytes(a)
    vals=(t.U*k)();cnt=(t.I*9)()
    lo=ct.create_string_buffer(n+16);hi=ct.create_string_buffer(n+16);adr=ct.addressof(ct.c_ubyte.from_buffer(a))
    scores=[[]for _ in range(4)];dig=None
    for r in range(4):
     for m in [(j+r)%4 for j in range(4)]:
      if m==1:
       t0=time.perf_counter_ns()
       proof=c.dedup(a,raw,phase,n,vec)
       took=time.perf_counter_ns()-t0
      else:
       ct.memset(ct.addressof(vals),r+1,4*k)
       if m==0:
        t0=time.perf_counter_ns()
        rc=t.DLL.stock17(raw,len(raw),phase,plain,k,n,vals)
        took=time.perf_counter_ns()-t0
       else:
        ct.memset(ct.addressof(lo),r+1,n+16);ct.memset(ct.addressof(hi),r+1,n+16)
        t0=time.perf_counter_ns()
        rc=t.new.unknown21(raw,len(raw),phase,n,adr,k,m-2,vals,cnt,lo,hi)
        took=time.perf_counter_ns()-t0
        assert tuple(cnt[7:])==(n,len(raw))
        val=sha(lo.raw[:n]+hi.raw[:n])
        if dig is None:dig=val
        assert dig==val
       assert not rc and bytes(vals)==vec
      scores[m].append(took)
    out.append(dict(tag=slot,octets=cut,k=k,classes=proof['classes'],n=n,crc=sha(vec),bounds=dig,ns=scores))
    print(slot,cut,k,proof['classes'],[round(st.median(s)*1e-6,2)for s in scores],flush=True)
 save(dst,out)
def briefly(out):
 for count in [1,2,3]:
  sub=[x for x in out if x['octets']==count];k=sum(x['k']for x in sub)
  assert k==[1515,368,4][count-1]
  print(count,k,sum(x['classes']for x in sub),[round(sum(st.median(x['ns'][m])for x in sub)*1e-6,3)for m in range(4)])
if __name__=='__main__':
 if len(sys.argv)==4:run(*map(Path,sys.argv[1:]));briefly(read(Path(sys.argv[3])))
 else:briefly(read(P/'kernel.json'))