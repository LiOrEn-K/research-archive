"""No inventory is read by this bounded single-gap search. Inputs: unmounted partition image; output: offsets and digests only."""
from pathlib import Path
import hashlib,sys,json,zlib,time,ctypes as ct,mmap,itertools
P=Path(__file__).resolve().parent
I=ct.c_int64;A=ct.c_int
so=ct.CDLL(str(P/'seek.dll'))
so.seek6.argtypes=[ct.c_char_p,A,A,A,A,A,A,ct.POINTER(I),ct.POINTER(A),A]
keys='cuts tried custom fallback replays inflater_in inflater_out tokens zero_trails zero_input lookups hits invalid_hit size_hit rejected valid same_end admits cache_payload'.split()
H=lambda b:hashlib.sha256(b).hexdigest()
def trial(data,left,gap,span,m,step):
 stats=(I*len(keys))();cap=8192;out=(A*(3*cap))();t=time.perf_counter_ns()
 if len(data)<20:return dict(mode=m,ns=0,metrics={k:0 for k in keys},hits=[])
 k=so.seek6(data,len(data),left,gap,span,m,step,stats,out,cap)
 if k==-2:
  cap=int(stats[keys.index("valid")])
  assert 8192<cap<=left//4096*(gap//4096)
  out=(A*(3*cap))()
  k=so.seek6(data,len(data),left,gap,span,m,step,stats,out,cap)
 elapsed=time.perf_counter_ns()-t
 assert k>=0,(m,k)
 d=dict(zip(keys,stats))
 assert d['tried']==d['rejected']+d['replays']and k==d['valid']
 hits=[]
 for i in range(k):
  a,b,n=out[3*i:3*(i+1)];raw=data[:a]+data[b:b+n]
  z=zlib.decompressobj(31);o=z.decompress(raw)
  assert z.eof and not z.unused_data and not z.unconsumed_tail
  hits.append(dict(cut=a,jump=b-a,size=len(raw),sha256=H(raw),output_sha256=H(o),output_size=len(o)))
 return dict(mode=m,ns=elapsed,metrics=d,hits=hits)
def heads(d):
 pos=0;found=0;false=[];t=time.perf_counter_ns()
 while True:
  q=d.find(b'\x1f\x8b\x08',pos)
  if q<0:break
  pos=q+3
  if q%4096:continue
  found+=1;z=zlib.decompressobj(31);total=0
  try:
   for j in range(q,min(len(d),q+268435456),65536):
    total+=len(z.decompress(d[j:j+65536]))
    if z.eof or total>2**31:break
   if not z.eof:false.append(q)
  except zlib.error:false.append(q)
 return found,false,time.perf_counter_ns()-t
def save(dst,result):
 dst.with_suffix('.tmp').write_text(json.dumps(result,separators=(',',':')))
 dst.with_suffix('.tmp').replace(dst)
def run(path,dst,order='3210',gap=4194304,left=65536,span=262144,step=512):
 with path.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as d:
  h=H(d);total,seq,ns=heads(d);rows=[]
  base=dict(binary=H((P/'seek.dll').read_bytes()),image=path.name,sha256=h,aligned=total,failed=len(seq),scan_ns=ns,left=left,gap=gap,span=span,step=step,order=order)
  print(base,flush=True)
  if dst.is_file():
   old=json.loads(dst.read_text());rows=old.pop('cases')
   assert {k:v for k,v in base.items()if k!='scan_ns'}=={k:v for k,v in old.items()if k!='scan_ns'}
   assert all(r["same"]for r in rows),"interrupted on disagreement"
   assert [r['pos']for r in rows]==seq[:len(rows)];base=old
  for i,a in enumerate(seq):
   if i<len(rows):continue
   data=d[a:a+left+gap+span];rr=[]
   for m in order[i%len(order):]+order[:i%len(order)]:
    row=trial(data,left,gap,span,int(m),step);rr.append(row)
   ok=all((v['metrics']['tried'],v['hits'])==(rr[0]['metrics']['tried'],rr[0]['hits']) for v in rr)
   rows.append(dict(pos=a,runs=rr,same=ok))
   save(dst,dict(base,cases=rows))
   print(i+1,ok,rr[0]['metrics']['tried'],[(r['mode'],round(r['ns']/1e6,1),len(r['hits']))for r in rr],flush=True)
   if not ok:raise RuntimeError('audit mismatch')
  assert len(rows)==len(seq)
if __name__=='__main__':
 if not __debug__:raise SystemExit('Use Python without -O.')
 run(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3]if len(sys.argv)>3 else '3210',*map(int,sys.argv[4:]))