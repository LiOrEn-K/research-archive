"""Independent per-bin reference, timing and instrumentation for the fixed external corpus."""
from driver import *
from time import perf_counter_ns as now
import wave,subprocess,json,platform,statistics
import collections
def hashb(data):return hashlib.sha256(data).hexdigest()
def digest(a):return hashb(np.ascontiguousarray(a,dtype='<i8').tobytes())
def mono(p):
 r=subprocess.run(['ffmpeg','-nostdin','-v','error','-i',str(p),'-map','0:a:0','-ac','1','-ar','48000','-f','s16le','-'],stdout=subprocess.PIPE,check=True)
 return np.frombuffer(r.stdout,dtype='<i2')
def read(path):return json.loads(path.read_text('utf8'))
def globalbest(rows):
 idx=int(np.argmax(rows[:,0]));return rows[idx,:2].tolist()
def heuristic(x,ref0):
 # Uses all local tops (including ties) of abs(raw); keeps boundary regions via full reference for evaluation.
 # The only test is whether the known first maximizer is covered, not a timing baseline.
 center=(ref0[:,1]-22)//4
 ix=np.nonzero((center>=0)&(center<len(x))&(ref0[:,0]>0))[0]
 u=np.pad(np.abs(x.astype(np.int32)),3)
 owners=(u[1:-1]>=u[:-2])&(u[1:-1]>=u[2:])
 c=center[ix]+2; rank={}
 for j in [0,1,2]:
  keep=np.logical_or.reduce([owners[c+k]for k in range(-j,j+1)])
  rank[j]=int((~keep).sum())
 return dict(eligible=len(ix),uncovered_earliest=rank)
def check_trouble(x,gold):
 n=len(x);seen=0;cases=[]
 for i,(val,t) in enumerate(gold.tolist()):
  if val<=32768*8192:continue
  a=i*4800;b=min(n,a+4800)
  if a>=b:continue
  if np.max(np.abs(x[a:b].astype(np.int32)))>=32768:continue
  seen+=1
  if len(cases)<4:cases.append((i,val,t))
 return dict(overs=seen,examples=cases)
def bench(p,x,B=128,nb=4800,repeat=7):
 gold=ref(x,nb)
 back=globalbest(gold)
 # P=direct integer, V=SIMD. Same history, tie rule, and output matrix in each.
 runs=['P0','P1','P2','P3','P4','P5','P6','P9','P10','P11','P12','P13','P16','P17','P18','P19','P20','V0','V1','V2','V3','V4','V5','V8','V11','V12']
 details={}
 def trial(k,nb=nb):
  return scan(p,x,nb,int(k[1:]),B,k.startswith('P'))
 for k in runs:
  z=trial(k);assert np.array_equal(z[:,:2],gold),k
  assert globalbest(trial(k,0))==back,k
  assert (z[:,2]<=4*nb).all()and (z[:,2]>=0).all()
  details[k]=dict(work=int(z[:,2].sum()),raw_centres=int(z[:,5].sum()),ns=[])
 assert details['P0']['work']==details['V0']['work']==4*(len(x)+11)
 assert details['P17']['work']==details['P18']['work']==details['P19']['work']==details['P20']['work']
 krep=max(1,100000//len(x))
 for j in range(repeat):
  a=(j*9)%len(runs)
  seq=runs[a:]+runs[:a]
  for k in (seq if j%2==0 else seq[::-1]):
   stamp=now()
   for _ in range(krep):z=trial(k)
   tt=now()-stamp
   assert np.array_equal(z[:,:2],gold)
   details[k]['ns'].append(tt/krep)
 for k in runs:details[k]['median']=statistics.median(details[k]['ns'])
 return dict(samples=len(x),pcm_sha256=hashb(x.tobytes()),bins=len(gold),maximum=back,result_sha256=digest(gold),heur=heuristic(x,gold),over=check_trouble(x,gold),trials=details)
def main():
 if not __debug__:raise RuntimeError('Disable -O')
 cfg=read(D/'protocol.json')
 for f,h in cfg['pins'].items():assert hashb((D/f).read_bytes())==h,f
 p=load('gate.dll')
 src=Path(sys.argv[1]);dst=Path(sys.argv[2])
 print('python',sys.version,'numpy',np.__version__,'ffmpeg',subprocess.check_output(['ffmpeg','-version']).decode('utf8','replace').splitlines()[0],flush=True)
 with dst.open('x',encoding='utf8')as out:
  for group in ('音频留出','节目留出'):
   names=read(D/(group+'.json'))
   for v in names:
    f=src/group/v['name']
    assert hashb(f.read_bytes())==v['sha256']
    x=mono(f)
    ans=bench(p,x)
    print(json.dumps(dict(group=group,name=f.name,**ans),ensure_ascii=False),file=out,flush=True)
    print(group,f.name,len(x),ans['bins'],ans['maximum'],flush=True)
if __name__=='__main__':main()