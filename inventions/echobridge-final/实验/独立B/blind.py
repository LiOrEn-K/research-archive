"""Offline ZIP recovery on a selected sparse sector pool. Reads only the supplied ECHOPG03 file.
No truth files, filesystem metadata, filename filters, physical location priors or hardcoded member lengths.
Profile: non-Zip64, unencrypted; EOCD and central directory on one cluster; all local headers on first
cluster; last member begins with stored blocks and can contain an independently verifiable ZIP.
"""
from pathlib import Path
import collections,hashlib,io,json,math,re,struct,time,zipfile,zlib
import numpy as np
B=4096
lf=b'PK\x03\x04'; cd=b'PK\x01\x02'; eocd=b'PK\x05\x06'
sha=lambda b:hashlib.sha256(b).hexdigest()
crc=zlib.crc32
def read(path):
 raw=Path(path).read_bytes()
 if raw[:8]!=b'ECHOPG03': raise ValueError('unexpected format')
 n=struct.unpack_from('<I',raw,8)[0]
 assert n*(B+8)+12==len(raw)
 ids=struct.unpack_from('<%dQ'%n,raw,12)
 assert tuple(sorted(set(ids)))==ids
 return sha(raw),{y:raw[12+8*n+B*i:12+8*n+B*(i+1)] for i,y in enumerate(ids)}
def tails(pg):
 for k,p in pg.items():
  for m in re.finditer(re.escape(eocd),p):
   i=m.start()
   if i+22>B:continue
   a,b,n,nt,sz,at,com=struct.unpack_from('<4H2IH',p,i+4)
   length=at+sz+22+com
   if a or b or n!=nt or n==0 or sz>i or i+22+com>B:continue
   if (length-1)%B+1!=i+22+com or length>8*1024*1024:continue
   j=i-sz; entries=[];volume=set()
   for r in range(n):
    if j+46>i or p[j:j+4]!=cd:break
    _,v,flag,method,mt,md,c,cs,ns,f,x,h,d,_,_,off=struct.unpack_from('<6H3I5H2I',p,j+4)
    if flag&9 or method not in (0,8) or j+46+f+x+h>i:break
    volume.add(d)
    entries.append((off,(v,flag,method,mt,md,c,cs,ns,f),p[j+46:j+46+f]))
    j+=46+f+x+h
   if j==i and len(entries)==n and len(volume)==1:
    yield k,length,at,sorted(entries),volume.pop()
def pair(head,entries,at):
 end=0; last=None
 for off,fields,name in entries:
  if off!=end or off+30>B or head[off:off+4]!=lf:return
  got=struct.unpack_from('<5H3I2H',head,off+4)
  if got[:-1]!=fields or head[off+30:off+30+got[-2]]!=name:return
  start=off+30+got[-2]+got[-1]
  end=start+got[6]
  last=(start,end,got[2],got[5],got[7])
 if end==at: return last
def valid(blob,last=None):
 try:
  with zipfile.ZipFile(io.BytesIO(blob))as z:
   li=z.infolist()
   if not li or sum(x.file_size for x in li)>64*1024**2 or any(x.compress_type not in (0,8)for x in li):return False
   for k in li:
    payload=z.read(k)
    if len(payload)!=k.file_size or crc(payload)!=k.CRC:return False
    if k.compress_type==8:
     a=k.header_offset+30+sum(struct.unpack_from('<HH',blob,k.header_offset+26))
     dec=zlib.decompressobj(-15)
     if dec.decompress(blob[a:a+k.compress_size],len(payload)+1)!=payload or not dec.eof or dec.unused_data:return False
   if last:
    a,b,m,c,n=last
    x=zlib.decompressobj(-15);s=x.decompress(blob[a:b],n+1)
    if x.eof and not x.unused_data and len(s)==n and crc(s)==c:return s
    return False
   return True
 except (zipfile.BadZipFile,RuntimeError,ValueError,OverflowError,zlib.error,EOFError,struct.error):return False
def singles(pg,head,tail,length):
 n=(length+B-1)//B
 checked=0;out=[]
 for i in range(1,n+1):
  loc=list(range(head,head+i))+list(range(tail+1-(n-i),tail+1))
  if len(set(loc))!=n or loc[-1]!=tail or not all(q in pg for q in loc):continue
  if i<n and loc[i]==loc[i-1]+1:continue
  checked+=1
  v=b''.join(pg[x]for x in loc)[:length]
  if valid(v):out.append(sha(v))
 return {'possible_split_points_including_contiguous':n,'readable':checked,'valid':out}
def stored(p,off):
 if off<0 or off+5>len(p) or p[off]&6:return
 n,inv=struct.unpack_from('<HH',p,off+1)
 if inv+n==65535:return n
def full(blob,last):
 a,b,m,c,n=last
 z=zlib.decompressobj(-15)
 try:s=z.decompress(blob[a:b],n+1)
 except zlib.error:return
 if z.eof and len(s)==n and not z.unused_data:return s
def runs(ids,length):
 ss=[]
 for q in ids:
  part=min(B,length);length-=part
  if ss and ss[-1][0]+ss[-1][1]==q*B:ss[-1][1]+=part
  else:ss.append([q*B,part])
 assert length==0
 return ss
def influence(pagecrc,rest):
 # zlib is affine over GF(2). Differences remove the constant term.
 bias=crc(bytes(B));r=crc(rest)
 columns=[crc(rest,1<<i)^r for i in range(32)]
 table=np.zeros((4,256),np.uint32)
 for i in range(4):
  for v in range(1,256):table[i,v]=int(table[i,v&(v-1)])^columns[8*i+((v&-v).bit_length()-1)]
 x=pagecrc^bias
 return table[0,x&255]^table[1,(x>>8)&255]^table[2,(x>>16)&255]^table[3,x>>24]
def fold(cols,syn,meta):
 # Width 1..3. All page orders allowed; vectorized over pairs. Exact dictionary handles collisions.
 bins=collections.defaultdict(list)
 for i,v in enumerate(cols[0]):bins[int(v)].append(i)
 meta['same_first_contribution_extra_pages']=len(cols[0])-len(bins)
 meta['exact_tests_after_bitmap']=0
 if len(cols)<3:
  meta['pair_probes']=1 if len(cols)==1 else len(cols[0])
  for j,v in enumerate([0] if len(cols)==1 else cols[1]):
   for i in bins.get(int(v)^syn,[]):
    if len(cols)==1:yield [i]
    elif i!=j:yield [i,j]
  return
 u,v=cols[1:];m=len(u)
 mask=(1<<20)-1
 hi=np.zeros(1<<20,bool);lo=np.zeros_like(hi)
 hi[cols[0]>>12]=True;lo[cols[0]&mask]=True
 meta['pair_probes']=m*m
 for t in range(0,m,48):
  x=(u[t:t+48,None]^syn)^v[None,:]
  a,b=np.nonzero(hi[x>>12]&lo[x&mask])
  meta['exact_tests_after_bitmap']+=len(a)
  for l,j in zip(a.tolist(),b.tolist()):
   for i in bins.get(int(x[l,j]),[]):
    if i!=t+l and i!=j and t+l!=j:yield [i,t+l,j]
def verify_inner(inner):
 return inner.startswith(lf) and bool(valid(inner))
def adjacency_control(cols,keys,syndrome):
 # Independent fast competitor: a 3-page gap has at most two physical runs.
 if len(cols)!=3:return {}
 beg=time.perf_counter();where={k:i for i,k in enumerate(keys)}
 first=collections.defaultdict(list);third=collections.defaultdict(list)
 for i in range(len(keys)):
  first[int(cols[0][i])].append(i);third[int(cols[2][i])].append(i)
 probes=0;matches=set()
 for i,k in enumerate(keys):
  j=where.get(k+1)
  if j is None:continue
  probes+=2
  for a in first.get(syndrome^int(cols[1][i])^int(cols[2][j]),[]):
   if a!=i and a!=j:matches.add((keys[a],k,k+1))
  for c in third.get(syndrome^int(cols[0][i])^int(cols[1][j]),[]):
   if c!=i and c!=j:matches.add((k,k+1,keys[c]))
 return {'probes':probes,'matches':sorted([list(z)for z in matches]),'search_seconds':time.perf_counter()-beg}
def initial_deflate_control(header,keys,pg):
 # A purely syntactic inner prefix filter without reading inner or outer checksum.
 if header[:4]!=lf or len(header)<30:return None
 mode,u=struct.unpack_from('<HH',header,6)
 if mode&9 or u!=8:return None
 us=struct.unpack_from('<I',header,22)[0]
 begin=30+sum(struct.unpack_from('<HH',header,26))
 if begin>=len(header) or us>64*1024**2:return None
 d=zlib.decompressobj(-15)
 try:remain=us-len(d.decompress(header[begin:],us+1))
 except zlib.error:return None
 if remain<=0 or d.eof:return None
 t=time.perf_counter();count=0
 for k in keys:
  z=d.copy()
  try:part=z.decompress(pg[k],remain+1)
  except zlib.error:continue
  if not z.eof and not z.unconsumed_tail and len(part)<=remain:count+=1
 return {'tested':len(keys),'pass':count,'search_seconds':time.perf_counter()-t}
def solve(pg,head,tail,length,last):
 start,end,method,c,n=last
 result={'head':head,'tail':tail,'size':length,'member':last,'anchored':[]}
 if not (method==8 and start+5<B and n<=64*1024**2):return result
 p=pg[head];l=stored(p,start)
 if not l or p[start]&1:return result
 nxt=start+5+l;pos,off=divmod(nxt,B);gap=pos-1
 result.update(first_stored=l,next_header_position=nxt,missing_slots=gap)
 if gap not in (1,2,3) or off+5>B:return result
 extent=(length-1)//B
 anchors=[k for k,v in pg.items()if stored(v,off)!=None and k!=head]
 result['second_anchor_hits']=len(anchors)
 for key in anchors:
  # Follow every byte-aligned LEN/NLEN transition forward; allow jumps at those anchors, not within a span.
  def path(page,at,path0,hops):
   j,x=divmod(at,B)
   v=stored(pg[page],x)
   if v is None:return
   h=at+5+v
   if h>end:return
   w,y=divmod(h,B)
   if w<=j:return
   hs=hops+[(at,page,v)]
   # Fallback branch: from this anchor to the EOCD all pages are contiguous.
   if page+(extent-j)==tail:
    sq=list(range(page,tail+1))
    if all(q in pg for q in sq):yield path0+sq,hs
   if pg[page][x]&1 or w>=extent or y+5>B or len(hs)>64:return
   sq=list(range(page,page+w-j))
   if not all(q in pg for q in sq):return
   for q,d in pg.items():
    if stored(d,y) is not None and q not in path0 and q not in sq:yield from path(q,h,path0+sq,hs)
  unique=set()
  for suffix,hops in path(key,nxt,[],[]):
   if len(suffix)+pos!=extent+1 or len(set(suffix+[head]))!=len(suffix)+1 or tuple(suffix)in unique:continue
   unique.add(tuple(suffix))
   # The first unknown page must be wholly inside uncompressed bytes. Its end and that of
   # every gap page must precede any compressed block by a full 32 KiB DEFLATE history.
   rest=b''.join(pg[q]for q in suffix)[:length-pos*B]
   trial=p+bytes(gap*B)+rest
   j=start;blocks=[]
   while j<end:
    v=stored(trial,j)
    if v is None:break
    blocks.append(v)
    if trial[j]&1:break
    j+=5+v
   un= B-start-5
   if un<0 or un+gap*B>l or sum(blocks)-un-gap*B<32768:continue
   baseline=full(trial,last)
   if not baseline:continue
   banned=set([head]+suffix)
   keys=[q for q in pg if q not in banned]
   if len(keys)<gap:continue
   arr=np.array([crc(pg[q])for q in keys],dtype=np.uint32)
   cols=[influence(arr,baseline[un+(i+1)*B:])for i in range(gap)]
   syndrome=c^crc(baseline)
   diag={'hops':hops,'stored_lengths':blocks,'safe_stored_bytes_after_gap':sum(blocks)-un-gap*B,
         'fixed':suffix,'eligible_pages':len(keys),'ordered_distinct_assignments':math.perm(len(keys),gap),
         'matches':[],'inner_accepted':[],'theoretical_random_crc_matches':math.perm(len(keys),gap)/2**32}
   for seq in (range(gap),range(len(keys)-gap,len(keys))):
    check=full(p+b''.join(pg[keys[i]]for i in seq)+rest,last)
    predicted=crc(baseline)
    for t,i in enumerate(seq):predicted^=int(cols[t][i])
    assert crc(check)==predicted
   result['anchored'].append(diag)
   beg=time.perf_counter()
   for idx in fold(cols,syndrome,diag):
    unknowns=[keys[i]for i in idx]
    v=p+b''.join(pg[q]for q in unknowns)+rest
    inner=valid(v,last)
    assert inner
    valid_inner=verify_inner(inner)
    ids=[head]+unknowns+suffix
    pack={'slots':unknowns,'sha256':sha(v),'inner_pass':valid_inner,
          'gap_runs':1+sum(y!=x+1 for x,y in zip(unknowns,unknowns[1:])),
          'island_start_count':sum(q-1 not in pg for q in unknowns)}
    diag['matches'].append(pack)
    if valid_inner:diag['inner_accepted'].append(dict(sha256=sha(v),inner_sha256=sha(inner),runs_pool_bytes=runs(ids,length),lcns=ids))
   diag['outer_crc_pass']=len(diag['matches'])
   diag['inner_pass']=len(diag['inner_accepted'])
   diag['fold_seconds']=time.perf_counter()-beg
   diag['adjacency']=adjacency_control(cols,keys,syndrome)
   if gap==3:assert diag['adjacency']['matches']==sorted(t['slots']for t in diag['matches']if t['gap_runs']<=2)
   diag['inner_prefix']=initial_deflate_control(p[start+5:],keys,pg)
 return result
def analyze(checksum,pg):
 t=time.perf_counter()
 heads=[k for k,p in pg.items()if p.startswith(lf)]
 ft=list(tails(pg));items=[]
 for tail,length,at,entries,volume in ft:
  for head in heads:
   last=pair(pg[head],entries,at)
   if not last:continue
   obj=solve(pg,head,tail,length,last)
   obj['central_directory_start_disk_field']=volume
   obj['single']=singles(pg,head,tail,length)
   items.append(obj)
 return {'pool_sha256':checksum,'unit':B,'pages':len(pg),'pk_starts':len(heads),'single_page_directories':len(ft),'pairs':items,'seconds':time.perf_counter()-t}
def run(path):return analyze(*read(path))
if __name__=='__main__':
 import sys
 report=run(sys.argv[1])
 print(json.dumps(report,indent=1))

