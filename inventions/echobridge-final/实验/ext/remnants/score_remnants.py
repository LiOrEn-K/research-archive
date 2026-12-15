"""Score observations only after completing the primary-table-free scan."""
import json,hashlib,sys
from pathlib import Path
sys.dont_write_bytecode=True
from scan_remnants import HERE,MarkedView,visible_ranges,B,write,require,Reject

def read(p):return json.loads(Path(p).read_text('utf-8-sig'))
def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def key(e):return tuple(tuple(x)for x in e['runs']),e['size'],e['output_size'],e['sha256'],e['output_sha256']
def verify_barrier(blocked,bytecount):
 # No disk reads: check every boundary, incl. an adjacent pair of excluded tables.
 class Virtual:
  def __len__(self):return bytecount
  def __getitem__(self,k):return 1
 v=MarkedView(Virtual(),blocked)
 tests=0
 for p,q in blocked:
  for k in (p,q-1,slice(p,q),slice(p-1,p+1),slice(q-1,q+1),slice(p-1,q+1)):
   tests+=1
   try:v[k]
   except Reject as e:require(str(e)=='masked')
   else:raise Reject('boundary permitted')
 for p,q in v.visible:
  require(v[p:q]==1 and v[p]==1 and v[q-1]==1)
  tests+=3
 return tests
def grade(source,destination,refs):
 raw=read(source);leaf=read(HERE.parent/'leaf.json')
 prior={j['image']:j for j in leaf['images']}
 targets={q['image']:q for q in (read(p)for p in refs)}
 require(set(targets)=={v['image']for v in raw['input_views']}and len(targets)==len(refs))
 for p in [HERE/'scan_remnants.py',HERE.parent/'extent_scan.py']:require(digest(p)==raw['sources'][p.name],'scanner version')
 out=[]
 for v in raw['input_views']:
  image=v['image'];base=targets[image];prev=prior[image]
  require(base['image_sha256']==prev['image_sha256'] and base['size']==v['bytes'],'reference')
  wanted={key(x) for x in base['entries']if x['format']=='gzip'and len(x['runs'])>1 and x['size']>B}
  exposed={key(x)for x in v['hits']}
  inline={key(x)for x in v['hits']if x['origin']=='inline'}
  exact={key(x)for x in v['hits']if x['inode_shape']}
  external={key(x)for x in v['hits']if x['origin']=='aligned_leaf'}
  old={key(x)for x in prev['fragmented']}
  blocked=v['table_ranges']
  require(sum(q-p for p,q in blocked)==v['masked'])
  for row in v['hits']:
   for start,num in row['runs']+[[row['extent_header'],60 if row['origin']=='inline'else B]]:
    require(all(start+num<=p or start>=q for p,q in blocked),'overlap')
  summary=dict(image=image,masked=v['masked'],bound_tests=verify_barrier(blocked,v['bytes']),targets=len(wanted),
    original_external=len(wanted&old),external_after=len(wanted&external),external_set_unchanged=external==old,
    inline_records=sum(x['origin']=='inline'for x in v['hits']),inline_files=len(wanted&inline),
    inode_shape_files=len(wanted&exact),union=len(wanted&exposed),unexplained=len(wanted-exposed),
    outside=len(exposed-wanted),correct_starts=sorted(x[0][0][0]for x in wanted&exposed))
  print(summary)
  out.append(summary)
 write(destination,dict(masked_sha256=digest(source),volumes=out))
if __name__=='__main__':grade(sys.argv[1],sys.argv[2],list(map(Path,sys.argv[3:])))
