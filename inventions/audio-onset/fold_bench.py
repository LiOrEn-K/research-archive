from fold import *
def run(f,x,w=4800):
 y=truth(x,w); n=len(x)+11
 # Interleave kernels and measure medians, including memory setup, not convolution reference or file decoding.
 modes=[(str(i),i,128,1) for i in range(55)]+[(str(i)+'s',i,64,1)for i in [1,2,10]]+[(str(i)+'g',i,128,8)for i in [5,6]]
 z={}
 for name,m,b,g in modes:
  a,v=rolling(f,x,m,w,b,g)
  if not np.array_equal(a,y):raise RuntimeError('mismatch: '+name)
  z[name]=dict(counts=v.tolist(),ns=[])
 for i,k in enumerate([12,13,11,14,21,22,19,20,15,16]):
  assert z[str(23+i)]['counts'][0]<=z[str(k)]['counts'][0]
 assert z['0']['counts'][0]==4*n
 for i in range(42,55):
  q=z[str(i)];c=q['counts']
  q['tap_terms']=12*c[0]+7*(c[8]+c[12])+6*c[10]
  assert c[10]<=c[11]<=2*c[10]
  if i not in (47,48):
   assert c[3]==c[8]+c[9]
   ref=z['20' if i in (49,50,54) else '30']['counts']
   assert c[0]+c[11]==ref[0]
 assert z['51']['tap_terms']<=z['42']['tap_terms']
 assert z['51']['counts'][8]<=z['53']['counts'][8]
 for j in range(7):
  h=(11*j)%len(modes);order=modes[h:]+modes[:h]
  for name,m,b,g in (order if j%2==0 else order[::-1]):
   t=time.perf_counter_ns()
   a,v=rolling(f,x,m,w,b,g)
   z[name]['ns'].append(time.perf_counter_ns()-t)
   if v.tolist()!=z[name]['counts']or not np.array_equal(a,y):raise RuntimeError(name)
 for k in z:z[k]['median']=statistics.median(z[k]['ns'])
 return dict(samples=len(x),pcm=hashb(x.tobytes()),windows=4*max(0,n-w)+1,runs=len(y),result=digest(y),modes=z)
def main():
 if not __debug__:raise RuntimeError('no -O')
 cfg=read(D/'S4.json')
 for name,dig in cfg['pins'].items():assert hashb((D/name).read_bytes())==dig,name
 f=loadflow()
 with Path(sys.argv[2]).open('x',encoding='utf8')as out:
  for group in ['终测留出','交叉留出','滑窗留出','节目留出','音频留出']:
   for r in read(D/(group+'.json')):
    p=Path(sys.argv[1])/group/r['name']
    assert hashb(p.read_bytes())==r['sha256']
    x=mono(p)
    ans=run(f,x)
    print(json.dumps(dict(group=group,name=p.name,**ans),ensure_ascii=False),file=out,flush=True)
    print(group,p.name,ans['windows'],ans['runs'],flush=True)
if __name__=='__main__':main()
