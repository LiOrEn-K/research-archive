from sweep import *
def one(t):
 x,y=t
 d=plain(extract(y))
 (o,g),(p,v)=x['runs'];assert g==49152 and p!=o+g
 report=dict(file=x['path'],sha=x['sha256'],old=y['sha256'],runs=x['runs'],separation=p-o-g,tests=[])
 with (root/x['image']).open('rb',buffering=0)as w:
  w.seek(o);adj=w.read(x['size'])
  report['contiguous_exact']=hd(adj)==x['sha256']
  for c in [g-1024,g-512,g,g+512]:
   before=physical(w,x['runs'],0,c);after=physical(w,x['runs'],c+512,x['size'])
   ctx=next(contexts(before,[c]))[1]
   a=fix(before,after,d,ctx)
   b=dict(solve(before,after,d,ctx,collections.Counter(),True))
   patch=physical(w,x['runs'],c,c+512)
   must(hd(before+patch+after)==x['sha256'])
   report['tests'].append(dict(c=c,left=patch in a,F1=patch in b,wrong=len((a.keys()|b.keys())-{patch})))
 return report
if __name__=='__main__':
 with concurrent.futures.ProcessPoolExecutor(4)as pool,open(sys.argv[1],'x')as w:
  for row in pool.map(one,pairs('op')):print(json.dumps(row),file=w)