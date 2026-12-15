"""Exercise every unresolvable-by-contiguity header, including single-jump successes.
Accept the same physical paths, not just aggregate counts. One file at a time, resumable."""
from batch14 import *
def main(img,src,dst,order):
 q=json.loads(src.read_text());assert len(q['cases'])==q['failed']
 with img.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as d:
  assert H(d)==q['sha256'];t,starts,ns=heads(d)
  assert starts==[e['pos']for e in q['cases']]
  pars=[65536,524288,65536,524288,262144]
  meta=dict(image=img.name,hash=q['sha256'],dll=H((P/'batch14.dll').read_bytes()),order=order,parameters=pars,expected=len(starts))
  rows=[]
  if dst.exists():
   prev=json.loads(dst.read_text());rows=prev.pop('cases')
   assert meta==prev and all(e['same']for e in rows)and [e['pos']for e in rows]==starts[:len(rows)]
  for i,p in enumerate(starts):
   if i<len(rows):continue
   raw=d[p:p+sum(pars)]
   result=[test(raw,*pars,int(ch,16))for ch in order[i%len(order):]+order[:i%len(order)]]
   same=all(m['hits']==result[0]['hits']for m in result)
   counted={m['metrics']['tried']for m in result if m['mode']not in (4,7)}
   rows.append(dict(pos=p,same=same,same_population=len(counted)==1,runs=result))
   save(dst,dict(meta,cases=rows))
   print(i+1,p,same,counted,len(result[0]['hits']),flush=True)
   if not same:raise ValueError('physical results diverged')
  if not rows:save(dst,dict(meta,cases=[]))
if __name__=='__main__':
 if not __debug__:raise SystemExit('Use Python without -O.')
 main(*(Path(x) for x in sys.argv[1:4]),sys.argv[4])