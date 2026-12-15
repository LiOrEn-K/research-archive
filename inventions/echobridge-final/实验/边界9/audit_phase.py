"""Independent phase audit. The ordinary gzip oracle enumerates full physical tuples,
not a table of accepted transitions. The command builder writes precise 48-bit matches
and 15-bit EOB symbols; none of those manufactured cases counts as field recovery.
"""
import argparse,hashlib,json,sys,zlib
from pathlib import Path
G=4096
def H(data):return hashlib.sha256(data).hexdigest()
def need(cond,*context):
 if not cond:raise ValueError(context)

def block(kind,res,final=True,dx=8191,marker=-1):
 # Canonical dynamic LL tree: one symbol each at widths 1..14; EOB,284 have width 15.
 # Distances 0..13 have widths 1..14; 28,29 have width 15. CL 0..15 all four bits.
 emit,val,done=fix.bits()
 ll=[0]*286
 for j in range(13):ll[65+j]=j+1
 ll[285]=14;ll[256]=ll[284]=15
 dd=list(range(1,15))+[0]*14+[15,15]
 def head(last):
  val(4+int(last),3);val(29,5);val(29,5);val(15,4)
  for k in (16,17,18,0,8,7,9,6,10,5,11,4,12,3,13,2,14,1,15):val(4 if k<16 else 0,3)
  for k in ll+dd:emit(k,4)
 def eob():emit(32766,15)
 head(final)
 lead=bytearray(b'A'*128)
 if marker>=0:lead[marker]=66
 for c in lead:
  if c==65:val(0,1)
  else:emit(2,2)
 # Seed the history beyond 32 KiB using 128 length-258, distance-1 matches.
 for _ in range(128):emit(16382,14);emit(0,1)
 prefix=17+3*19+4*(286+30)+128+int(marker>=0)+128*15
 fill=8*G-res-prefix
 need(fill>0,'fill');val(0,fill)
 raw=lead+b'A'*(128*258+fill)
 if kind=='match':
  emit(32767,15);val(30,5);emit(32767,15);val(dx,13)
  raw+=b'A'*257
 elif kind=='literal':
  emit(8190,13);raw+=b'M'
 else:need(kind=='eob')
 eob()
 if not final:
  # An unaligned, non-final EOB followed immediately by a second dynamic table.
  # It starts with a distance-32768 match, so prefix history is genuinely required.
  head(True);emit(32767,15);val(30,5);emit(32767,15);val(8191,13);eob()
  raw+=b'A'*257
 member=fix.frame(done(),raw,fix.extra(G))
 need(zlib.decompress(member,31)==raw,'frame')
 return member
def precision():
 gap=b'\xa5'*G
 for what,width in [('match',48),('literal',13),('eob',15)]:
  for final in (True,False):
   for residual in range(width):
    member=block(what,residual,final)
    body=member[:G]+gap+member[G:2*G]+gap+member[2*G:]
    label=f'{what}-{int(final)}-{residual:02}'
    # The diagnostic label records generated geometry only; drivers are not given it.
    step=(32,257,512,8192)[residual%4]
    size=len(member)-2*G
    need(size>=8)
    args=(G,G,G,G,size)
    yield 'positive-'+label,body,args,step,None
    if size>8:
     yield 'negative-truncated-'+label,body,args[:-1]+(size-1,),step,None
    v=bytearray(body);v[-8]^=1
    yield 'negative-crc-'+label,bytes(v),args,step,None
    w=bytearray(body);w[-4]^=1
    yield 'negative-size-'+label,bytes(w),args,step,None
 for c in ('same','different','copies'):
  middle=[]
  for j in range(64):
   m=block('match',47,True,0 if c=='copies'else j*2,j if c=='different'else 0)
   if not j:source=m
   middle.append(m[G:2*G])
  # 64 live histories can share a landing offset. Vary only unused distance bits,
  # or retain the exact same output size but move one earlier literal (CRC changes).
  body=source[:G]+gap+b''.join(middle)+gap+source[2*G:]
  yield 'positive-64-'+c,body,(G,64*G,G,64*G,len(source)-2*G),512,None
def audit(case):
 name,d,args,step,truth=case
 paths,geometric=fix.oracle(d,*args)
 if name.startswith('positive-'):need(paths,name)
 if name.startswith('negative-'):need(not paths,name)
 if truth:need(truth in paths,name)
 rows=[]
 row=dict(name=name,sha256=H(d),limits=args,step=step,geometric=geometric,oracle=len(paths),paths_sha256=fix.digest(paths))
 if len(paths)<5:row['paths']=paths
 if truth:row['physical_match']=truth in paths
 for mode in (0,1,2):
  try:
   r=phase.test(d,*args,mode,step)
   got=sorted(fix.compact(e)for e in r['hits']);m=r['metrics']
   metrics={k:m[k]for k in ('tried','replays','valid','replayCount','done','loads','groups','states','distinct','edge_tokens','tokens','micro','pairs','rows','range_test','exact','zero_input','zero_trails')}
   q=dict(mode=mode,passed=paths==got,accepted=len(got),**metrics)
   if paths!=got:
    q['lost']=sorted(set(paths)-set(got))[:2];q['extra']=sorted(set(got)-set(paths))[:2]
  except Exception as exc:q=dict(mode=mode,passed=False,error=repr(exc))
  rows.append(q)
 row['results']=rows
 row['passed']=all(t['passed']for t in rows)
 if row['passed']:
  row['same_scope']=len(set(tuple(t[x]for x in ('tried','replays','loads','groups','states','distinct','exact','replayCount'))for t in rows))==1
  row['passed']=row['same_scope']
 if not row['passed']:print('MISMATCH',name,row,flush=True)
 return row
def summary(rows):
 s=dict(cases=len(rows),passed=sum(q['passed']for q in rows),geometric=sum(q['geometric']for q in rows),
     positive=sum(q['oracle']>0 for q in rows),accepted=sum(q['oracle']for q in rows))
 for k in ('tried','micro','edge_tokens','tokens','pairs','rows','exact','replays','replayCount','loads','zero_input'):
  s[k]=[sum(r['results'][i].get(k,0)for r in rows)for i in range(3)]
 return s
if __name__=='__main__':
 if not __debug__:raise SystemExit('Do not use -O')
 opts=argparse.ArgumentParser(description=__doc__)
 opts.add_argument('engine',type=Path);opts.add_argument('output',type=Path)
 opts.add_argument('--fixtures',type=Path,default=Path(__file__).parent)
 opts.add_argument('--fedora',type=Path);opts.add_argument('--reference',type=Path)
 opt=opts.parse_args();base=opt.engine.resolve();fixtures=opt.fixtures.resolve()
 need(not opt.output.exists(),'choose a fresh report path');need((opt.fedora is None)==(opt.reference is None))
 def versions():return {k:H((base/k).read_bytes())for k in ('phase.py','phase.cpp','phase.dll','codebook.hpp','seek.py','seek.dll')}
 before=versions()
 sys.path.insert(0,str(fixtures));sys.path.insert(0,str(base))
 import phase,audit_two as fix
 need(Path(phase.__file__).resolve().parent==base and phase.P==base)
 need(Path(fix.__file__).resolve().parent==fixtures)
 report=dict(engine=before,fixtures=H(Path(fix.__file__).read_bytes()),script=H(Path(__file__).read_bytes()),python=sys.version.split()[0],zlib=zlib.ZLIB_RUNTIME_VERSION)
 sets=[('precision',precision()),('controls',fix.manufactured())]
 if opt.fedora:sets.append(('fedora',fix.real(opt.fedora,opt.reference)))
 for label,cases in sets:
  r=[audit(case)for case in cases]
  report[label]=r;report[label+'_total']=summary(r)
  print(label,report[label+'_total'],flush=True)
 need(before==versions(),'inputs changed')
 good=all(t['passed']for label,_ in sets for t in report[label]);report['passed']=good
 tmp=opt.output.with_suffix('.tmp')
 with tmp.open('x',encoding='utf8')as f:json.dump(report,f,separators=(',',':'))
 tmp.replace(opt.output)
 if not good:raise SystemExit(1)
