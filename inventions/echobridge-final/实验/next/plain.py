"""Full enumeration using stock gzip with no grammar/cache logic.
Checkpoint stays in the user's supplied work path; timing never used as single-thread latency."""
from pathlib import Path
import json,ctypes as c,sys,hashlib,time,zlib,random,concurrent.futures as cf
P=Path(__file__).parent.resolve()
D=c.CDLL(str(P/'plain.dll'));A=c.c_int;I=c.c_int64
D.plain.argtypes=[c.c_char_p,A,A,A,c.POINTER(I),c.POINTER(A)]
H=lambda b:hashlib.sha256(b).hexdigest()
def main(src,seed,log,out,threads,limit):
 q=json.loads(seed.read_text())
 assert len(q['cases'])==q['failed']
 heads=[r['pos']for r in q['cases']if not r['runs'][0]['hits']]
 with open(src,'rb')as f:
  assert hashlib.file_digest(f,'sha256').hexdigest()==q['sha256']
  chunks={}
  for p in heads:f.seek(p);chunks[p]=f.read(1441792)
 signature=H((P/'plain.dll').read_bytes()+seed.read_bytes())
 done={};started=time.monotonic()
 if log.exists():
  for s in log.read_text().splitlines():
   j=json.loads(s);assert j['id']==signature
   key=tuple(j['job']);assert key not in done;done[key]=j
 def visit(job):
  if limit and time.monotonic()-started>limit:return None
  p,x,g=job;b=chunks[p]
  stats=(I*5)();pairs=(A*6144)()
  t=time.monotonic_ns();n=D.plain(b,len(b),x,g,stats,pairs)
  ns=time.monotonic_ns()-t
  assert n>=0,n
  hits=[]
  for k in range(n):
   m,h,z=pairs[3*k:3*k+3];a=x*4096;y=a+g*4096;v=y+m+h
   raw=b[:a]+b[y:y+m]+b[v:v+z];o=zlib.decompress(raw,31)
   hits.append([a,g*4096,m,h,z,H(raw),H(o)])
  return dict(id=signature,job=job,work=list(stats),ns=ns,hits=hits)
 jobs=[(p,x,g)for p in heads for x in range(1,17)for g in range(1,129)]
 random.Random(271828).shuffle(jobs)
 queue=[j for j in jobs if j not in done]
 with log.open('a',encoding='ascii')as fw,cf.ThreadPoolExecutor(max_workers=threads)as work:
  for r in work.map(visit,queue):
   if r is None:continue
   fw.write(json.dumps(r,separators=(',',':'))+'\n')
   done[tuple(r['job'])]=r
   if len(done)%128==0:
    fw.flush();print(len(done),len(jobs),sum(a['work'][2]for a in done.values()),round(time.monotonic()-started,2),flush=True)
 rows=[]
 for p in heads:
  v=[x for k,x in done.items() if k[0]==p]
  rows.append(dict(pos=p,tasks=len(v),work=[sum(x['work'][i]for x in v)for i in range(5)],ns_sum=sum(x['ns']for x in v),hits=sorted(k for x in v for k in x['hits'])))
 res=dict(input=q['sha256'],id=signature,jobs=len(jobs),complete=len(done)==len(jobs),done=len(done),threads=threads,last_wall=time.monotonic()-started,cases=rows)
 out.with_suffix('.tmp').write_text(json.dumps(res,indent=1));out.with_suffix('.tmp').replace(out)
 print(res['done'],res['complete'])
if __name__=='__main__':
 if not __debug__:raise SystemExit('Use Python without -O.')
 main(*map(Path,sys.argv[1:5]),int(sys.argv[5]),int(sys.argv[6])if len(sys.argv)>6 else 0)