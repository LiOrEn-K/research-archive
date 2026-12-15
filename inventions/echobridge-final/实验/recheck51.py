"""Revision test. Inputs from assay.py; no tuning on a new holdout."""
from assay import *
import assay
assay.lib5=ct.CDLL(str(P/'repair51.dll'))
assay.lib5.project_set.argtypes=lib5.project_set.argtypes
def run1(e,cache):
 meta=e['window'];ix=meta['native_ix']
 if len(ix)<3:return
 d=(cache/(e['key']+'.raw')).read_bytes();allw=(cache/(e['key']+'.w')).read_bytes()
 assert H(d+allw)[:24]==e['key']
 w=b''.join(allw[i*32768:i*32768+32768]for i in ix)
 res={k:e[k]for k in ['key','image','inode','gap']}
 ref=invoke(d,meta,w,0,True)[0];modes=[];timings={};not_applicable={}
 for m in range(9):
  try:got,c,_=invoke(d,meta,w,m,True)
  except ValueError as ex:
   code=ex.args[0][0]
   if m>=7 and code in (-4,-5):
    not_applicable[m]=code;continue
   raise
  assert got==ref
  modes.append(m);timings[m]=[]
 for i in range(len(modes)):
  for m in modes[i:]+modes[:i]:
   v,c,t=invoke(d,meta,w,m)
   assert v[:2]==ref[:2]
   timings[m].append(int(t))
 res.update(hash=ref[2],k=len(ix),n=meta['n'],unavailable=not_applicable,times=timings)
 return res
def zero():
 w=(bytes(range(256))*128)*3;cases=0
 for last,d,stop in [(True,b'\x03\x00',16),(False,b'\x00\x00\x00\xff\xff',40)]:
  m=dict(phase=0,stop=stop,final=last,n=0)
  for mode in range(9):
   (cs,nxt,v),c,t=invoke(d,m,w,mode,True)
   assert cs==[0]*3 and nxt==(bytes(len(w))if last else w)and v==H(b'')
   cases+=1
 return cases
def main(cache,dst,paths):
 tests=zero();rows=[];entries=collect(cache)
 for p in paths:entries.extend(e for e in json.load(open(p))if e.get('key'))
 for e in entries:
  r=run1(e,cache)
  if not r:continue
  rows.append(r)
  if len(rows)%10==0:print(len(rows),flush=True)
 out=dict(zero=tests,rows=rows)
 dst.with_suffix('.tmp').write_text(json.dumps(out,separators=(',',':')));dst.with_suffix('.tmp').replace(dst)
if __name__=='__main__':
 if not __debug__:raise SystemExit('Use Python without -O.')
 main(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3:])