"""Target-assisted geometry ablation; varying the donor end may leave no supporting right anchor."""
from fcontrols import *
def free_end(d,l,g):
    n=len(g)
    p=next((i for i,(a,b) in enumerate(zip(g,d[l:]))if a!=b),min(n,len(d)-l))
    for k in range(3):
        i=min(p,n-k)
        j=d.find(g[i+k:],l+i,l+n+1536)
        if j>=0:
            r=j+n-i-k
            assert r<=l+n+1536 and d[l:l+i]+g[i:i+k]+d[j:r]==g
            return k,r
    return None,None
for label in ['focal-noble','deb12-deb13','deb10-pi','op','fresh']:
 xys={x['sha256']:(x,y)for x,y,m,po in (dataset()if label=='fresh'else jobs(label,'four'))}
 for r in map(json.loads,open('再铸/实测/反证-'+label+'.jsonl',encoding='utf8')):
  x,y=xys[r['sha']];d=plain(extract(y));a=extract(x);c=r['c'];l=r['l'];n=r['n'];k,i,j,u=r['op']
  m=next(contexts(a[:c],[c]))[1][-1]
  actual=plain(a)[m:m+n]
  value,end=free_end(d,l,actual)
  assert not r['single_le2'] or value is not None and value<=r['single_min_insert']
  print(json.dumps(dict(tag=label,sha=r['sha'],path=r['path'],c=c,single_min=r['single_min_insert'],free_min_le2=value,free_delta=end-n-l if end else None)))
