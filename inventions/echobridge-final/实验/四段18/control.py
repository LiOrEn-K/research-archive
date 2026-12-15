"""Independent ordinary zlib controls and deterministic boundary checks.
Sample subsets are defined solely by distance rank; they are not success rates."""
from pathlib import Path
from collections import Counter
import json,sys,subprocess,time,zlib,gzip,random,hashlib,itertools,math
from four import G,LIMIT,sha,load,check,save,seeds,extent,lens,engine,details,search
HERE=Path(__file__).resolve().parent
KEYS='cuts first_jumps first_kept second_edges second_branches third_edges viable_trials selected_edges tested consumed emitted accepted'.split()
def ordinary(pos,raw,p,k,s,mod=1,part=0):
 st=time.perf_counter()
 x=subprocess.run([str(HERE/'baseline.exe'),*map(str,[p,k,s,mod,part])],input=raw,capture_output=True,check=True)
 elapsed=time.perf_counter()-st
 j=json.loads(x.stdout);m=dict(zip(KEYS,j['stats'],strict=True))
 check(m['accepted']==len(j['paths']),'positive count')
 check(m['tested']<=m['viable_trials'] and (mod!=1 or part or m['tested']==m['viable_trials']),'scope')
 hits=[details(pos,raw,t) for t in j['paths']]
 return dict(version=j['version'],limits=[p,k,s],modulus=mod,r=part,hits=sorted(hits,key=lambda h:h['runs']),metrics=m,seconds=elapsed)
def geometric(p,k):return math.comb(p,3)*k**3
def direct(data,p,k,s):
 hits=[];count=0
 for a in range(G,(p-2)*G+1,G):
  for b in range(G,(p-1)*G-a+1,G):
   for c in range(G,p*G-a-b+1,G):
    for d,e,f in itertools.product(range(G,k*G+1,G),repeat=3):
     y=a+b+c+d+e+f
     if y>=len(data):continue
     count+=1;base=data[:a]+data[a+d:a+d+b]+data[a+d+b+e:y-f]+data[y:y+s]
     try:
      z=zlib.decompressobj(31);v=z.decompress(base,LIMIT+1)
     except zlib.error:continue
     if z.eof and len(v)<=LIMIT and not z.unconsumed_tail and len(z.unused_data)<len(base)-(a+b+c):
      hits.append(details(0,data,(a,d,b,e,c,f,len(base)-a-b-c-len(z.unused_data))))
 return sorted(hits,key=lambda h:h['runs']),count
def grade(res,ref,raw,img):
 q=load(ref)
 check(q['image_sha256']==res['sha256'] and Path(q['image']).name==img.name,'image inventory')
 out=[]
 for r in res['cases']:
  pos=r['pos'];target,=[e for e in q['entries'] if e['runs'][0][0]==pos]
  with img.open('rb')as f:
   chunks=[]
   for a,n in target['runs']:
    f.seek(a);chunks.append(f.read(n))
  orig=b''.join(chunks);z=zlib.decompressobj(31);v=z.decompress(orig)
  check(z.eof and not z.unused_data and not z.unconsumed_tail and sha(orig)==target['sha256'] and sha(v)==target['output_sha256'],'inventory consistency')
  check(len(orig)==target['size'] and len(v)==target['output_size'],'sizes')
  exact=same=0
  for h in r['hits']:
   exact+=h['runs']==target['runs']
   packed=b''.join(raw[a-pos:a-pos+n]for a,n in h['runs'])
   same+=packed==orig and all(h[k]==target[k]for k in ['size','output_size','sha256','output_sha256'])
  out.append(dict(pos=pos,name=target['name'],paths=len(r['hits']),correct_runs=exact,equal_bytes=same))
 return out
def capture(img,seed,res):
 p,k,s=res['limits'];dx,starts,up=seeds(seed)
 check(dx==res['sha256'] and up==res['source']and starts==res['heads']==[r['pos']for r in res['cases']],'source')
 check(len(starts)==1,'only one-case run')
 pos=starts[0]
 with img.open('rb')as f:
  f.seek(pos);raw=f.read(lens(p,k,s))
 check(sha(raw)==res['cases'][0]['band_sha256'] and len(raw)==lens(p,k,s),'band')
 return pos,raw
def segment(img,seed,resfile,dest,mod,part):
 check(not dest.exists(),'choose unused destination')
 res=load(resfile);p,k,s=res['limits'];pos,raw=capture(img,seed,res)
 prev=res['cases'][0]['hits']
 row=ordinary(pos,raw,p,k,s,mod,part)
 def subset(h):
  a=h['runs'];gap=(a[1][0]-sum(a[0]))//G
  return ((gap-1)%mod)==part
 check([h for h in prev if subset(h)]==row['hits'],'sample disagreement')
 row.update(pos=pos,band=sha(raw),source=sha(resfile.read_bytes()),exe=sha((HERE/'baseline.exe').read_bytes()),geometric=geometric(p,k)//k*sum(i%mod==part for i in range(k)),passed=True)
 save(dest,row);print(row['metrics'],round(row['seconds'],2),flush=True)
def checker(img,seed,resfile,inventory,dest):
 check(not dest.exists(),'choose unused destination')
 res=load(resfile);pos,raw=capture(img,seed,res)
 ref=grade(res,inventory,raw,img)
 check(len(ref)==1 and ref[0]['correct_runs']==1 and ref[0]['equal_bytes']==ref[0]['paths'],'unexpected real paths')
 save(dest,dict(checker=sha(Path(__file__).read_bytes()),source=sha(resfile.read_bytes()),inventory=sha(inventory.read_bytes()),grade=ref,passed=True))
 print(ref,flush=True)
if __name__=='__main__':
 check(__debug__,'use python without -O')
 if sys.argv[1]=='grade':checker(*map(Path,sys.argv[2:]))
 elif sys.argv[1]=='segment':segment(*map(Path,sys.argv[2:6]),*map(int,sys.argv[6:]))