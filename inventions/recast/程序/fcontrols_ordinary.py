"""Post-hoc negative check: direct normalized local compression without q, CRC projection or cut search."""
from fcontrols import *
from recast import positions, closebit, transcribe
from lens import anchor
import re
labels=['focal-noble','deb12-deb13','deb10-pi','op','fresh']
def norm(b):
 for label,pattern,replacement in [('rstrip', rb'[ \t]+\n', b'\n'),('paragraph',rb'\n\.PP\n',b'\n.P\n'),('apostrophe',rb"\\'",b"'")]:
  yield label,re.sub(pattern,replacement,b)
for label in labels:
 xys={x['sha256']:(x,y)for x,y,m,po in (dataset()if label=='fresh'else jobs(label,'four'))}
 recs=list(map(json.loads,(P.parent/'实测'/('反证-'+label+'.jsonl')).read_text('utf8').splitlines()))
 for t in recs:
  x,y=xys[t['sha']];a=extract(x);d=plain(extract(y));c=t['c'];before=a[:c];after=a[c+512:]
  p,initial,h,m=next(contexts(before,[c]))[1];keep=c*8-p
  low=int.from_bytes(before[p//8:],'little')>>(p%8);right=int.from_bytes(after[:8],'little')
  trials=0;hits=[]
  for l in anchor(initial,d):
   for name,content in norm(d[l:l+6144]):
    if content==d[l:l+6144]:continue
    trials+=1
    out=closebit(transcribe(initial,content,9),h,keep+4096,keep,low,right)
    if not out:continue
    part=out[0]
    try:plain(before+part+after)
    except (ValueError,zlib.error):continue
    if part==a[c:c+512]:hits.append(name)
  print(json.dumps(dict(tag=label,sha=t['sha'],c=c,path=t['path'],double=t['op'][0]<0,delta=t['delta'],trials=trials,matches=hits)))
