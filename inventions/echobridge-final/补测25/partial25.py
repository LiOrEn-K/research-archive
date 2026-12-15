"""Stage 25: Keep the LOW bytes of gzip ISIZE, then use ordinary zlib only.
Commands: Python partial25.py (offline) OR Python partial25.py root traceRoot freshOutputDirectory.
Inputs for the latter: 3 unmounted public research images, 17 previously generated traces.
The benchmark masks fields in memory; not a physical read error. No files recovered to disk."""
import sys,hashlib,struct,json,mmap,zlib,collections,itertools
from pathlib import Path
if not __debug__:raise SystemExit('运行时不要加 -O')
sys.dont_write_bytecode=True
P=Path(__file__).resolve().parent
E=P.parent/'实验'
sha=lambda x:hashlib.sha256(x).hexdigest()
def read(j):return json.loads(j.read_text('utf8'))
def save(p,value):
 with p.open('x',encoding='utf8')as f:json.dump(value,f,ensure_ascii=False,indent=1)
def rows():
 for name,sub in [('fed','独立A'),('f12','外部C'),('deb','外部E')]:
  q=read(E/'noisize'/(name+'.json'))
  for i,row in enumerate(q['rows']):
   if row['k']:yield name,sub,q,i,row,q['tails'][row['idx']]
def export(root,traces,dst):
 sys.path.insert(0,str(E/'next'))
 import trace17 as t
 dst.mkdir(parents=True,exist_ok=False)
 meta=[];checked=set()
 for name,sub,q,i,row,b in rows():
  tr=traces/name/(str(i)+'.trace');v=tr.with_suffix('.crc').read_bytes()
  assert sha(v)==row['stock'] and len(v)==row['k']*4
  end=b['end'];n=b['out'];p=b['a'];slot=name+str(i)
  with (root/sub/q['image']).open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as d,tr.open('rb')as g,mmap.mmap(g.fileno(),0,access=mmap.ACCESS_READ)as ev:
   if name not in checked:assert sha(d)==q['sha'];checked.add(name)
   assert sha(ev)==row['sha']and len(ev)==row['k']*t.R
   body=d[p//8:end-8];crc,x=struct.unpack_from('<II',d,end-8)
   sizes=[];ids=[]
   for j in range(row['k']):
    m=struct.unpack_from('<I',ev,j*t.R+8)[0]+n
    if (m&255)==(x&255):ids.append(j)
    sizes.append(m&0xffffffff)
   # The one-byte list contains every longer-prefix match.
   for start in range(0,len(ids),32):
    js=ids[start:start+32];raw=b''.join(ev[j*t.R:(j+1)*t.R]for j in js)
    vals=(t.U*len(js))()
    ok=t.DLL.stock17(body,len(body),p%8,raw,len(js),n,vals)
    assert ok==0 and bytes(vals)==b''.join(v[j*4:j*4+4]for j in js)
   mini=struct.pack('<'+'I'*len(sizes),*sizes)+v
   with (dst/(slot+'.bin')).open('xb')as w:w.write(mini)
   meta.append(dict(slot=slot,crc=crc,size=x,digest=sha(mini),replayed=len(ids)))
   print(slot,row['k'],len(ids),flush=True)
 save(dst/'fields.json',meta)
def count(path):
 meta=read(path/'fields.json');series=list(rows())
 assert len(series)==len(meta)==17
 detail=[];allrows={}
 for (name,sub,q,i,r,b),m in zip(series,meta):
  k=r['k'];slot=name+str(i)
  assert slot==m['slot']
  bin=(path/(slot+'.bin')).read_bytes()
  assert len(bin)==k*8 and sha(bin)==m['digest'] and sha(bin[k*4:])==r['stock']
  values=list(struct.iter_unpack('<I',bin[k*4:]))
  sizes=[a[0]for a in struct.iter_unpack('<I',bin[:k*4])]
  crc=m['crc'];x=m['size']
  ok={j for j,(c,) in enumerate(values)if c==crc}
  assert len(ok)==len(r['crc_hits']) and all(sizes[j]==x for j in ok)
  prefix=[]
  for t in range(5):
   mask=(1<<(t*8))-1
   chosen=[j for j,s in enumerate(sizes)if not((s^x)&mask)]
   assert len(ok.intersection(chosen))==len(ok)
   if t==1:assert len(chosen)==m['replayed']
   if t==4:assert len(chosen)==r['size_hits']
   prefix.append(len(chosen))
   for key in [name,'all']:
    rec=allrows.setdefault(key,dict(after_size=[0]*5,after_crc=[0]*5,suffix_bytes=[0]*5))
    rec['after_size'][t]+=len(chosen);rec['after_crc'][t]+=len(ok);rec['suffix_bytes'][t]+=len(chosen)*b['out']
  detail.append(dict(slot=slot,size_matches=prefix,crc_matches=sorted(ok)))
 assert allrows['all']['after_crc']==[3]*5 and allrows['all']['after_size'][0]==180202
 return dict(groups=detail,total=allrows)
if __name__=='__main__':
 if len(sys.argv)==4:
  dst=Path(sys.argv[3]);export(*map(Path,sys.argv[1:]));a=count(dst);save(dst/'results.json',a)
 else:
  assert len(sys.argv)==1
  a=count(P/'摘要');assert a==read(P/'摘要'/'results.json')
 print(json.dumps(a['total'],indent=1))