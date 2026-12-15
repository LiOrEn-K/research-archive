import ctypes as ct,zlib,sys,time,json
from pathlib import Path
from pages import G,need,Pool,scan
D=8*G
def islands(hits):
 # edges (start, end, decoded, type), stored block start enclosed in [LEN*8-10, LEN*8-3]
 ix={a:(b,k,t) for a,b,k,t in hits}
 heads=set(ix)
 def lookup(pos):
  if pos in ix: return pos
  q=(pos+10)//8*8-8
  if q in ix and ix[q][2]==0:return q
 for b,k,t in ix.values():heads.discard(lookup(b))
 paths=[]
 for a in sorted(heads):
  h=[]
  while a is not None:
   b,k,t=ix[a]
   h.append((a,b,k,t));a=lookup(b)
  paths.append(h)
 return paths

def lib(skip=False):
 c=ct.CDLL(str(Path(__file__).with_name('skip.dll' if skip else 'edges.dll')))
 c.edge.argtypes=[ct.c_char_p,ct.c_int,ct.c_int,ct.c_char_p,ct.c_int,ct.c_int,ct.c_int,ct.c_int,ct.POINTER(ct.c_int)]
 c.part.argtypes=[ct.c_char_p]+[ct.c_int]*4+[ct.c_char_p,ct.c_int,ct.c_char_p,ct.c_int]
 c.append_crc.argtypes=[ct.c_uint,ct.c_uint,ct.c_int];c.append_crc.restype=ct.c_uint
 c.mark.argtypes=[ct.c_char_p]*3+[ct.c_int,ct.c_char_p]
 c.project.argtypes=[ct.c_char_p]*3
 c.build_index.argtypes=[ct.c_char_p]*3+[ct.c_int,ct.POINTER(ct.c_int),ct.c_int]
 c.fill_crc.argtypes=[ct.c_char_p,ct.c_int,ct.c_char_p,ct.POINTER(ct.c_int),ct.c_int]
 c.fill_crc.restype=ct.c_uint
 return c
DICTS=(bytes(32768),bytes((x&255) for x in range(1,32769)),bytes((x>>8) for x in range(1,32769)))
PAIRED=(bytes(range(256))*128, bytes((i&255)^((i>>8)+1) for i in range(32768)))
SKIP=(PAIRED[0],bytes((i>>8)+((i>>8)>=(i&255))for i in range(32768)))
def piece(c,d,phase,stop,last,hist,capacity):
 out=ct.create_string_buffer(capacity+1)
 n=c.part(d,len(d),phase,stop,last,hist,len(hist),out,len(out))
 if n<0:return None
 return out[:n]
class Graph:
 def __init__(self,hits,cap=6,seal=3,audit=False):
  self.seal=seal;self.audit=audit
  self.all=islands(hits); self.cap=cap;self.ctl=lib(seal==4);self.history=[];self.sample=None
  self.groups=[h for h in self.all if len(h)>=3 and h[-1][0]-h[0][0]>=D*6 and any(v[3]==2 for v in h)]
  self.memo={}
 def tail(self,g):
  return g[-2][1] if len(g)>1 else g[-1][0]
 def edges(self,d,l,groups):
  if l in self.memo:
   allowed={j for j,_ in groups};return [e for e in self.memo[l] if e[0] in allowed]
  k=(l//D+self.cap)*G;l0=l//8;left=d[l0:k];res=[]
  if len(left)!=k-l0:return []
  for j,h in enumerate(self.groups):
   a=h[0][0];p=a//D*G-(self.cap-1)*G
   if p<0:continue
   right=d[p:a//8+8];o=(ct.c_int*256)()
   c=self.ctl.edge(left,len(left),l%8,right,len(right),a-8*p,h[0][3]==0,G,o)
   need(c>=0,'native link failed')
   for i in range(c):
    x,y,n,b=o[i*4:i*4+4]
    if l0+x==p+y:continue
    res.append((j,l0+x,p+y,n,p*8+b))
  self.memo[l]=res;return self.edges(d,l,groups)
 def __call__(self,pool,p,m,h,C,N,crc,diff):
  need(not pool.order,'multi-extent mode needs raw image')
  d=pool.d;start=(p+h)*8;end=p+m+diff
  group=[(i,g) for i,g in enumerate(self.groups) if g[0][0]!=start and g[-1][0]-g[0][0]<C*8]
  head=next((x for x in self.all if x[0][0]==start),None)
  if not head:return
  tail={}
  for i,g in group:
   a=g[0][0];z=(a+7)//8
   if a>=end*8 or end*8-a>C*8 or g[-1][0]>=end*8 or end*8-g[-1][0]>D*32:continue
   # The first complete block can be skipped; its output size is known.
   v=g[0][1];pos=v//8;off=v%8
   if pos>=end:continue
   b=d[pos:end]
   if len(b)>24000000:continue
   out=piece(self.ctl,b,off,len(b)*8,1,bytes(32768),N)
   if out is not None:tail[i]=g[0][2]+len(out)
  if not tail:return
  log=dict(start=p,compressed=C,groups=len(group),finals=len(tail),nodes=0,edges=0,paths=0,wrong_length=0,wrong_output=0,checks=0,valid=0)
  self.history.append(log)
  prefix=sum(k for _,_,k,_ in head[:-1]);L=self.tail(head)
  memo={};seen=set()
  from collections import defaultdict
  from math import prod
  log.update(joins=0,half=0,full_pairs=0,chains=0,certified=0,audit_ok=0,patches=0,probes=0,classes=0,windows=0,part_calls=0,compressed_only=0,output_only=0,dual=0,part_bytes=0)
  span={j:sum(t[2] for t in g[:-1])for j,g in group}
  def narrow(paths,ns):
   # No tag values are used to reconstruct the archive. They only identify
   # which input positions can influence either this output or its successor window.
   if self.seal==0 or len(paths)<3:return paths
   states=[(b'',0)]*len(paths);pos=start
   for i,j in enumerate(ns):
    final=i+1==len(ns)
    stop=end*8 if final else self.tail(self.groups[j])
    byarc=defaultdict(list)
    for k,(chain,rr) in enumerate(paths):byarc[chain[i]].append(k)
    for (a,b,n),members in byarc.items():
     if a*8<=pos or b*8>=stop:return paths
     raw=d[pos//8:a]+d[b:(stop+7)//8]
     expected=n+(prefix if i==0 else 0)+(tail[j] if final else span[j])
     def run(hist,probe=False):
      log['part_calls']+=1;log['part_bytes']+=len(raw);log['probes']+=int(probe)
      return piece(self.ctl,raw,pos%8,len(raw)*8-(-stop%8),int(final),hist,expected)
     blocks=defaultdict(list)
     for k in members:blocks[states[k][0]].append(k)
     log['windows']+=len(blocks)
     pairs=None
     if self.seal in (2,3,4) and len(blocks)>(3 if self.seal==2 else 2) and expected<=3000000 and all(len(x)==32768 for x in blocks):
      if self.sample:self.sample(i,j,final,raw,pos%8,len(raw)*8-(-stop%8),expected,list(blocks))
      masks=ct.create_string_buffer(32768);dest=ct.create_string_buffer(32768)
      outs=[run(hist,True) for hist in (DICTS if self.seal==2 else SKIP if self.seal==4 else PAIRED)]
      if any(x is None or len(x)!=expected for x in outs):return paths
      if len(outs)==2:outs.append(None)
      need(self.ctl.mark(*outs,expected,masks)==0,'tag error')
      if not final and expected<32768:masks[expected:32768]=bytes([1])*(32768-expected)
      keyed={};projected=defaultdict(list)
      for hist,ids in blocks.items():
       v=self.ctl.project(hist,masks,dest)
       key=dest[:v];keyed.setdefault(key,hist);projected[keyed[key]].extend(ids)
      blocks=projected
      pairs=(ct.c_int*(2*min(expected,200000)))()
      count=self.ctl.build_index(*outs,expected,pairs,len(pairs)//2)
      if count<0:pairs=None
      else:template=ct.create_string_buffer(outs[0],expected)
     log['classes']+=len(blocks)
     for hist,ids in blocks.items():
      if log['part_bytes']>1400000000:return paths
      if pairs is None:
       ob=run(hist)
       if ob is None or len(ob)!=expected:return paths
       nxt=b'' if final else (hist+ob)[-32768:]
       c=zlib.crc32(ob)
      else:
       c=self.ctl.fill_crc(template,expected,hist,pairs,count)
       nxt=b'' if final else (hist+template[max(0,expected-32768):])[-32768:]
       log['patches']+=1
      for k in ids:states[k]=(nxt,self.ctl.append_crc(states[k][1],c,expected))
    pos=stop
   if self.audit:
    for (_,runs),(_,calc) in zip(paths,states):
     allbytes=b''.join(d[v:w] for v,w in runs)[h:]
     need(len(allbytes)==C and __import__('pages').check(allbytes,8,N,calc),'projected CRC mismatch')
     log['audit_ok']+=1
   log['certified']+=len(paths)
   return [x for x,(_,c) in zip(paths,states)if c==crc]
  def close(arcs,quotax,quotay,ns):
   log['chains']+=1
   sizes=list(map(len,arcs))
   log['full_pairs']+=prod(sizes)
   cut=min(range(len(arcs)+1),key=lambda k:prod(sizes[:k])+prod(sizes[k:]))
   need(prod(sizes[:cut])+prod(sizes[cut:])<=500000,'join budget')
   def gen(chunk,acc=0,k=0,links=()):
    if not chunk:
     log['half']+=1
     need(log['half']<8000000,'half limit')
     yield acc,k,links;return
    for a,b,n in chunk[0]:
     yield from gen(chunk[1:],acc+a-b,k+n,links+((a,b,n),))
   left=defaultdict(list);single=defaultdict(int);nk=defaultdict(int);paths=[]
   for x,k,links in gen(arcs[:cut]):
    left[x,k].append(links);single[x]+=1;nk[k]+=1
   for x,k,links in gen(arcs[cut:]):
    log['compressed_only']+=single[quotax-x];log['output_only']+=nk[quotay-k]
    for a in left.get((quotax-x,quotay-k),()):
     log['dual']+=1
     chain=a+links
     rr=list(zip([p]+[b for _,b,_ in chain],[a for a,_,_ in chain]+[end]))
     if any(y<=x for x,y in rr) or any(y>x2 for (_,y),(x2,_) in zip(sorted(rr),sorted(rr)[1:])):continue
     key=tuple(rr)
     if key in seen:continue
     seen.add(key);paths.append((chain,rr));log['joins']+=1
     need(log['joins']<=15000,'replay pool limit')
   for chain,rr in narrow(paths,ns):
     log['checks']+=1
     need(log['checks']*m<15000000000,'replay limit')
     data=b''.join(d[v:w] for v,w in rr)
     from pages import check
     if check(data[h:],8,N,crc):
      log['valid']+=1;yield data,rr
  def travel(l,x0,x1,y0,y1,arcs,used,ns):
   if x0+l//8-p>=m or y0>N or len(used)>12:return
   if l not in memo:
    dic=defaultdict(list)
    for j,a,b,n,w in self.edges(d,l,group):dic[j].append((a,b,n))
    memo[l]=[]
    for j,opts in dic.items():
     vals=[a-b for a,b,n in opts];nv=[n for a,b,n in opts]
     memo[l].append((j,opts,min(vals),max(vals),min(nv),max(nv)))
    log['nodes']+=1;log['edges']+=sum(map(len,dic.values()))
   for j,opts,lo,hi,low,high in memo[l]:
    if j in used:continue
    log['paths']+=1
    need(log['paths']<200000,'path limit')
    if j in tail:
     if not x0+lo<=-diff<=x1+hi:
      log['wrong_length']+=1;continue
     if not y0+low<=N-tail[j]<=y1+high:
      log['wrong_output']+=1;continue
     yield from close(arcs+[opts],-diff,N-tail[j]-prefix-sum(span[t]for t in used),ns+[j])
    else:yield from travel(self.tail(self.groups[j]),x0+lo,x1+hi,y0+low+span[j],y1+high+span[j],arcs+[opts],used|{j},ns+[j])
  yield from travel(L,0,0,prefix,prefix,[],set(),[])
if __name__=='__main__':
 pool=Pool(sys.argv[1]);idx=[tuple(map(int,l.split()))for l in open(sys.argv[2])]
 graph=Graph(idx)
 res=scan(pool,extra=graph,verbose=True);pool.close()
 print(graph.history)
 Path(sys.argv[3]).write_text(json.dumps([res,graph.history],indent=1),'utf8')
