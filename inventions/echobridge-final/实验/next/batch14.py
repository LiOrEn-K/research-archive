"""Extend the single-gap results to two positive forward gaps. No filesystem map or inventory."""
from seek import *
two=ct.CDLL(str(P/'batch14.dll'))
two.seek14.argtypes=[ct.c_char_p]+[A]*8+[ct.POINTER(I),ct.POINTER(A),A]
names=keys+'first groups states micro distinct pairs edge_tokens vector_calls rows range_test exact replayCount done msk loads fali active gates skip_pages skip_pairs index_ns solve_ns conventional hop_hit hop_miss hop_tokens too_short bank_size prepare_ns paused resumed blocked completed_after_pause requests peak_queue allocated_queue_bytes unique_page_keys peak_keys'.split()
def test(data,left,g1,mid,g2,span,way,step=512):
 if len(data)<20:return dict(mode=way,ns=0,metrics={k:0 for k in names},hits=[])
 stats=(I*len(names))()
 cap=8192;t=time.perf_counter_ns()
 while True:
  out=(A*(5*cap))()
  n=two.seek14(data,len(data),left,g1,mid,g2,span,way,step,stats,out,cap)
  if n!=-2:break
  if cap>=262144:raise ValueError('Too many hits for in-memory output')
  cap*=2
 ns=time.perf_counter_ns()-t
 assert n>=0,(n,way)
 m=dict(zip(names,stats))
 assert m['valid']+m['done']==n and m['tried']==m['replays']+m['loads']
 hits=[]
 for j in range(n):
  c,g,u,h,z=out[j*5:j*5+5];b=c+g;y=b+u+h
  raw=data[:c]+data[b:b+u]+data[y:y+z];q=zlib.decompressobj(31);o=q.decompress(raw)
  assert q.eof and not q.unused_data and not q.unconsumed_tail
  hits.append(dict(cut=c,gap1=g,mid=u,gap2=h,suffix=z,size=len(raw),output_size=len(o),sha256=H(raw),output_sha256=H(o)))
 return dict(mode=way,metrics=m,hits=hits,ns=ns)
def run2(img,source,dst,order='abcde',g1=524288,g2=524288,left=65536,mid=65536,span=262144,step=512):
 q=json.loads(source.read_text())
 assert len(q['cases'])==q['failed'] and all(e['same']for e in q['cases'])
 starts=[e['pos']for e in q['cases']if not e['runs'][0]['hits']]
 conf=dict(binary=H((P/'batch14.dll').read_bytes()),src=H(source.read_bytes()),positions=starts,order=order,left=left,g1=g1,g2=g2,mid=mid,span=span,step=step)
 rows=[]
 if dst.exists():
  old=json.loads(dst.read_text());rows=old.pop('cases')
  assert old==conf and [v['pos']for v in rows]==starts[:len(rows)]
  assert all(v['same']for v in rows)
 with img.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as d:
  assert H(d)==q['sha256']
  for i,p in enumerate(starts):
   if i<len(rows):continue
   data=d[p:p+left+g1+mid+g2+span];rr=[]
   for ch in order[i%len(order):]+order[:i%len(order)]:
    b=test(data,left,g1,mid,g2,span,int(ch,16),step)
    print(i,p,b['mode'],round(b['ns']/1e9,3),b['metrics']['tried'],b['metrics']['tokens'],len(b['hits']),flush=True)
    rr.append(b)
   ok=all(r['hits']==rr[0]['hits']for r in rr)
   rows.append(dict(pos=p,runs=rr,same=ok))
   save(dst,dict(conf,cases=rows))
   assert ok,'method disagreement'
if __name__=='__main__':
 if not __debug__:raise SystemExit('Use Python without -O.')
 run2(Path(sys.argv[1]),Path(sys.argv[2]),Path(sys.argv[3]),sys.argv[4],*map(int,sys.argv[5:]))
