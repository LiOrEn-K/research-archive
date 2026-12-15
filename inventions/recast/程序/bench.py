from graft import *
from recast import *
import json,os,struct,collections,subprocess,concurrent.futures,time,itertools
P=Path(__file__).resolve().parent
root=P.parent.parent
def hd(d):return hashlib.sha256(d).hexdigest()
def read(path):return json.loads(path.read_text('utf8'))
def extract(x):
 data=[]
 with (root/x['image']).open('rb')as r:
  for a,l in x['runs']:r.seek(a);data.append(r.read(l))
 b=b''.join(data);assert len(b)==x['size']and hd(b)==x['sha256']and hd(plain(b))==x['output_sha256']
 return b
def pairs(label):
 if label=='op':
  def suse(v):
   path=next((root.parent/'回声桥四期/外部D').glob('openSUSE-'+v+'*.inventory.json'))
   j=read(path)
   return [dict(x,image='../回声桥四期/外部D/'+j['image'],tag=v,path=x['logical_file'])for x in j['entries']]
  old=suse('11.4');new=suse('12.2')
 else:
  a,b=label.split('-')
  def rows(tag):return [x for x in read(root/('留出'if tag in ('focal','noble')else '取样')/'index.json')if x['tag']==tag]
  old=rows(a);new=rows(b)
 d={x['path']:x for x in old}
 seen=set()
 for x in new:
  y=d.get(x['path'])
  if not y or x['sha256']in seen or x['output_sha256']==y['output_sha256']:continue
  if min(x['size'],y['size'])<6000 or max(x['size'],y['size'])>(1<<19 if label=='op'else 1<<20):continue
  if label!='op':
   assert x['md5_verified'] and y['md5_verified'] and len(x['md5_expected'])==32
  seen.add(x['sha256']);yield x,y
def cuts(x,count):
 r=list(range(512,x['size']-520,512))
 if not count:return r
 return sorted(sorted(r,key=lambda pos:hd((x['path']+'#'+str(pos)).encode('utf8')))[:count])
def gz(data):
 r=subprocess.run([os.environ.get('GNUZIP','E:/msys64/usr/bin/gzip.exe'),'-nc9'],input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30,check=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
 b=r.stdout;must(plain(b)==data);return b[head(b):-8]
def rawz(data,level):
 z=zlib.compressobj(level,zlib.DEFLATED,-15)
 return z.compress(data)+z.flush()
def method(args):
 x,y,count,kind=args
 a=extract(x);b=extract(y);d=plain(b)
 ops=kind!='main'
 if ops:
  donor=Donor(b)
  full=plain(a);oracle=gz(full)
  truth=oracle==a[head(a):-8]
 rr=[];cache={}
 for cut,ctx in contexts(a,cuts(x,count)):
  before=a[:cut];after=a[cut+512:];patch=a[cut:cut+512]
  if not ctx:
   rr.append(dict(c=cut,status='no_table',methods=[]));continue
  p,init,h,m=ctx;locs=list(positions(init,d))
  if not locs:
   rr.append(dict(c=cut,status='no_anchor',methods=[]));continue
  got=fix(before,after,d,ctx)
  correct=got.get(patch,[]);bad=sum(t!=patch for t in got)
  names=set()
  if correct:names.add('local')
  if patch in b:names.add('donor')
  if x.get('md5_expected'):
   for t in got:must((hashlib.md5(before+t+after).hexdigest()==x['md5_expected'])==(patch==t))
  o=dict(c=cut,status='tried',methods=[],pos=m,anchors=len(locs),events=correct,bad=bad,wrong_plain=sum(plain(before+t+after)!=plain(a)for t in got if t!=patch))
  if ops:
   # Do not pass the reference suffix to compressors. Give them the whole decoded left side.
   prefix=zlib.decompressobj(31).decompress(before);must(len(prefix)==m)
   if truth:names.add('oracle')
   if cut>=head(a) and oracle[cut-head(a):cut-head(a)+512]==patch:names.add('oracle_block')
   for tok,meta in recover(before,after,512,donor,ctx)['claims'].items():
    if patch==tok:names.update(row[0]for row in meta)
   # Compare directly using the intact old data, preset/no dictionary and unbounded full recompression.
   si=cut-head(a)
   for loc in locs:
    z=d[loc:loc+6144];guess=prefix+d[loc:]
    if guess==full:names.add('whole_plain')
    if full[m:]in d and full[m:]==d[loc:]:names.add('tail_equal')
    for role,seed in [('none',b''),('old',d[max(0,loc-32768):loc]),('short',init[-4096:])]:
     guessbits=closebit(transcribe(seed,z,9),h,len(before)*8-p+4096,len(before)*8-p,int.from_bytes(before[p//8:],'little')>>(p%8),int.from_bytes(after[:8],'little'))
     if guessbits and guessbits[0]==patch:names.add(role)
    key=hd(guess)
    if key not in cache:
     if len(cache)>8:cache.clear()
     cache[key]=(gz(guess),rawz(guess,6),rawz(guess,9))
    for algo,data in zip(('gnu','z6','z9'),cache[key]):
     if data[si:si+512]==patch:names.add(algo)
     if patch in data:names.add(algo+'_any')
    # Stronger control: use the nearest matching prefix and reuse old token graph, when available.
    if len(z)>0:
     templ=zlib.compressobj(9,zlib.DEFLATED,-15,zdict=init)
     if patch in templ.compress(z)+templ.flush():names.add('dict_raw')
  o['methods']=sorted(names);rr.append(o)
 return dict(name=x['path'],new=x['sha256'],old=y['sha256'],md5=x.get('md5_expected'),size=x['size'],tests=rr)
def summarize(rows):
 c=collections.Counter();c['files']=len(rows)
 extra={'donor','native','relocate','recent','gnu_any','z6_any','z9_any','dict_raw','none','old'}
 for r in rows:
  hits=added=0
  for q in r['tests']:
   m=set(q['methods']);c['n']+=1;c[q['status']]+=1;c.update(m)
   if q.get('bad'):c['bad']+=1;c['wrong_plain']+=q['wrong_plain']
   if 'local'in m:
    hits+=1
    if q['events'][0][4] and q['events'][0][5]:c['both']+=1
    if not m&extra:added+=1;c['added']+=1
    if 'whole_plain'not in m:c['not_global']+=1
    if 'oracle_block'not in m:c['not_oracle']+=1
    if 'short'not in m and not m&extra:c['not_short']+=1
   if m&extra:c['other']+=1
  c['files_hit']+=bool(hits);c['files_added']+=bool(added)
 return c
if __name__=='__main__':
 lab,dst,n,kind=sys.argv[1:5]
 arr=list(pairs(lab));rows=[]
 with concurrent.futures.ProcessPoolExecutor(5)as pool,open(dst,'x',encoding='utf8')as w:
  for i,r in enumerate(pool.map(method,[(x,y,int(n),kind)for x,y in arr])):
   print(json.dumps(r,ensure_ascii=False,separators=(',',':')),file=w,flush=True);rows.append(r)
   if i%50==0:print(lab,i,len(arr),flush=True)
 print(summarize(rows))