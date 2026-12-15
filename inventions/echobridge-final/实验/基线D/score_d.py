"""Score immutable run paths and both length/hash pairs. Only this script opens references.
Also compare all recorded target addresses with classic block pointers directly on disk.
"""
from blind_d import *
from extend_d import u
from collections import Counter
FIELDS=('runs','size','sha256','output_size','output_sha256')
def exact(r,x):return bool(x['ok']and all(x[k]==r[k]for k in FIELDS))
def inode_audit(b,r,bs):
 sb=b[1024:2048]
 ipg=u(sb,40);isz=u(sb,88,2);dsz=max(32,u(sb,254,2))
 group,idx=divmod(r['inode']-1,ipg)
 loc=u(b,bs+dsz*group+8)*bs+isz*idx
 inode=b[loc:loc+isz];flags=u(inode,32)
 check(not flags&0x80000 and u(inode,4)==r['size']and u(inode,108)==0,'requires classic pointer mapping')
 ptrs=struct.unpack_from('<15I',inode,40)
 remaining=r['size'];runs=[];tables=[]
 def walk(ptr,depth):
  nonlocal remaining
  if remaining==0:return
  check(0<ptr<len(b)//bs,'pointer range')
  offset=ptr*bs
  if depth:
   tables.append([offset,bs])
   for q, in struct.iter_unpack('<I',b[offset:offset+bs]):
    walk(q,depth-1)
    if remaining==0:break
  else:
   n=min(remaining,bs)
   if runs and sum(runs[-1])==offset:runs[-1][1]+=n
   else:runs.append([offset,n])
   remaining-=n
 for i,p in enumerate(ptrs):walk(p,max(i-11,0))
 check(remaining==0 and r['runs']==runs and sorted(r['indirect'])==sorted(tables),'inode mapping mismatch')
 raw=b''.join(b[p:p+n]for p,n in runs);z=zlib.decompressobj(31);plain=z.decompress(raw)
 check(z.eof and not z.unused_data and not z.unconsumed_tail,'not one complete gzip member')
 check((len(raw),sha(raw),len(plain),sha(plain))==(r['size'],r['sha256'],r['output_size'],r['output_sha256']),'digest mismatch')
 return dict(inode=r['inode'],inode_offset=loc,flags=flags,direct_blocks=list(ptrs[:12]),table_blocks=[p//bs for p,n in tables],
  first_table_start=list(struct.unpack_from('<5I',b,tables[0][0]))if tables else [])
def score(name,folder,ext):
 path=folder/(name+'.inventory.json');raw=path.read_bytes();ref=json.loads(raw)
 blob=(ROOT/(name+'.blind.json.gz')).read_bytes();primary=json.loads(gzip.decompress(blob))
 check(sha(blob)==ext['primary_sha256'] and primary['image_sha256']==ref['image_sha256']==ext['image_sha256'],'record changed')
 a=primary['attempts'];unresolved=ext['unresolved']
 check(set(unresolved)=={p for p,t in a.items()if not any(x['ok']for x in t.values())},'supplement not limited to failures')
 targets={str(x['runs'][0][0]):x for x in ref['entries']}
 check(len(targets)==len(ref['entries'])and targets.keys()<=a.keys(),'truth coverage')
 flags=Counter();diagnostics=[];case_ids={}
 with (folder/(name+'.img')).open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as b:
  check(sha(b)==ref['image_sha256']and len(b)==ref['size']==primary['size'],'fresh image check')
  for start,r in targets.items():
   aud=inode_audit(b,r,primary['block_size']);flags[aud['flags']]+=1
   if not all(exact(r,a[start][mode])for mode in ('skip','table')):
    diagnostics.append(dict(file=r['logical_file'],start=int(start),truth_runs=r['runs'],truth_gaps=r['gaps'],pointer_audit=aud))
   case_ids[start]=dict(file=r['logical_file'],inode=r['inode'],compressed_sha256=r['sha256'],matches=[m for m,x in {**a[start],**unresolved.get(start,{})}.items()if exact(r,x)])
 original={'linear':('linear',),'skip':('skip',),'table':('table',),'cascade':MODES}
 supplemental={k:MODES+(k,)for k in ('group_prefix','single_1MiB','single_4MiB')}
 def measure(label,sequence):
  ok=[];fail=[];wrong=[]
  for p,r in targets.items():
   options={**a[p],**unresolved.get(p,{})}
   hit=next((options[m]for m in sequence if m in options and options[m]['ok']),None)
   if hit is None:fail.append(int(p))
   elif exact(r,hit):ok.append(p)
   else:wrong.append(int(p))
  out=dict(exact=len(ok),unique_compressed=len({targets[p]['sha256']for p in ok}),failed=len(fail)+len(wrong),failed_no_stream=sorted(fail),failed_path_or_digest=sorted(wrong))
  if label in MODES:out['non_target_valid']=sum(row[label]['ok']for p,row in a.items()if p not in targets)
  return out
 res=dict(image=name+'.img',image_sha256=ref['image_sha256'],inventory_sha256=sha(raw),scan_sha256=sha(blob),fs=ref['fs'],incompat_flags=primary['incompat_flags'],
  filtered_targets=len(targets),unique_compressed=len({r['sha256']for r in targets.values()}),aligned_gzip_signatures=len(a),inode_flags=dict(flags),seams=sum(len(r['runs'])-1 for r in targets.values()),
  original={m:measure(m,opts)for m,opts in original.items()},posthoc_cascade_then={m:measure(m,opts)for m,opts in supplemental.items()},diagnostics=diagnostics,cases_by_physical_start=case_ids)
 print(name,'heads',len(a),'targets',len(targets),'unique',res['unique_compressed'],'seams',res['seams'],'flags',res['inode_flags'],flush=True)
 for group in ('original','posthoc_cascade_then'):
  print(group,{k:(v['exact'],v['failed'],len(v['failed_path_or_digest']))for k,v in res[group].items()})
 return res
if __name__=='__main__':
 folder=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT.parent/'外部D'
 extension=(ROOT/'D_posthoc.json').read_bytes();ext=json.loads(extension)
 disks={name:score(name,folder,ext[name])for name in NAMES}
 rows=[x for d in disks.values()for x in d['cases_by_physical_start'].values()]
 out=dict(disks=disks,posthoc_sha256=sha(extension),combined_files=len(rows),combined_unique_compressed=len({x['compressed_sha256']for x in rows}),
  combined_seams=sum(d['seams']for d in disks.values()),exact_fields=list(FIELDS),cascade_order=list(MODES))
 print({k:v for k,v in out.items()if k!='disks'})
 print('D_results.json',dump(ROOT/'D_results.json',out))
