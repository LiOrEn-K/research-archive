"""Post-search check only. Truth available here, never required by blind.py.
Run after constructing the two source pools and after writing seed_blind.json.
"""
import hashlib, json, collections, time
from pathlib import Path
from seed_check import data_runs,physical,u
from blind import analyze,read,sha,valid,crc,struct,B

def run():
 audit={}
 for name in ['seed','dom']:
  truth=json.loads(Path(name+'_check.json').read_text())
  cache=Path(name+'_mosaic')
  if name=='seed':xmlhash=json.loads(Path('seed_windows.json').read_text())['xml_sha256']
  else:xmlhash=truth['xml_sha256']
  assert sha(Path('seed1.xml'if name=='seed'else'domex.xml').read_bytes())==xmlhash
  h,pg=read(name+'.dat')
  assert h==truth['pool_sha256']
  def source(pos,n):
   raw=(cache/str(pos)).read_bytes()
   assert len(raw)>=n
   return raw[:n]
  mbr=source(0,512);base=u(mbr,454,4)*512;boot=source(base,512);c=u(boot,11)*boot[13]
  assert base==truth['partition_offset']and c==B==truth['cluster']
  mftpos=base+u(boot,48,8)*c
  record=source(mftpos,1024);mft=data_runs(record,base,c)['runs']
  def pages(r):
   return [(x-base)//B+i for x,n in r['runs']for i in range((n+B-1)//B)]
  def assembled(r):
   return b''.join(pg[q]for q in pages(r))[:r['n']]
  rows=truth['objects'];ok=[];bad=[];mft_ok=[];frag=[];matches={};seen=[];modified=dict(pg)
  for r in rows:
   offset=physical(mft,int(r['inode'])*1024);buf=source(offset,1024)
   v=data_runs(buf,base,c)
   assert v['runs']==r['runs']and v['n']==r['n']
   ids=pages(v)
   seen.extend(ids)
   original=b''.join(source(x,n)for x,n in v['runs'])
   data=assembled(v)
   assert original==data and sha(data)==r['sha256']
   same=hashlib.sha1(data).hexdigest()==r['sha1'] and hashlib.md5(data).hexdigest()==r['md5']
   assert same==r['same']
   if same:ok.append(r['id'])
   else:bad.append(r['id'])
   if r.get('format')=='ZIP':
    assert same and valid(data)
    if u(buf,22)&1:mft_ok.append(r['id'])
    if len(v['runs'])>1:
     frag.append(r)
     matches[r['id']]={'size':v['n'],'sha256':sha(data),'raw_offset_mft':offset,'live':bool(u(buf,22)&1),'raw_runs':v['runs']}
   tail=r['n']%B
   if tail:
    fin=ids[-1]
    assert pg[fin][tail:]==bytes(B-tail)
    modified[fin]=pg[fin][:tail]+hashlib.shake_256(str(fin).encode()).digest(B-tail)
  assert len(seen)==len(set(seen))==len(pg)
  audit[name]={'pool_sha256':h,'xml_sha256':xmlhash,'selected_files':len(rows),'cluster_count':len(pg),
               'base':base,'all_mft_matched':len(rows),'md5_sha1_both_matched':len(ok),'mismatch_ids':bad,
               'metadata_direct_reads_valid_zip':mft_ok,'fragmented_truth':matches}
  if name!='seed':continue
  raw=json.loads(Path('seed_blind.json').read_text())
  assert raw['pool_sha256']==h
  def eval_result(report,target,condition):
   a=target['id'];head=pages(target)[0]
   entries=[p for p in report['pairs']if p['head']==head]
   assert len(entries)==1
   p=entries[0];cases=p['anchored']
   assert len(cases)==1
   g=cases[0]
   assert len(g['matches'])==g['outer_crc_pass']
   assert not p['single']['valid']
   hits=g['inner_accepted']
   ok=len(hits)==1 and hits[0]['sha256']==target['sha256'] and hits[0]['lcns']==pages(target) and [[addr+base,num]for addr,num in hits[0]['runs_pool_bytes']]==target['runs']
   ids=list(pages(target)[1:1+p['missing_slots']])
   adjacent=g['adjacency']['matches']
   yes=adjacent==[ids]
   removed=condition=='required_cluster_removed'
   if removed: assert not hits
   else: assert ok
   assert ok==any(i['sha256']==target['sha256']for i in g['matches'])
   extra={'outer_pass':g['outer_crc_pass'],'unique_outer_sha256':len(set(i['sha256']for i in g['matches'])),
          'inner_pass':len(hits),'physical_and_sha_exact':ok,
          'adjacency_probes':g['adjacency']['probes'],'adjacency_pass':len(adjacent),'adjacency_only_exact':yes,
          'available_pages':g['eligible_pages'],'pair_probes':g['pair_probes']}
   if condition=='original':
    extra.update(outer_only_wrong=sum(i['sha256']!=target['sha256']for i in g['matches']),
      inner_prefix=g['inner_prefix'],nominal_outer_orders=g['ordered_distinct_assignments'],
      transition_hops=g['hops'],single=p['single'],cen_start_disk=p['central_directory_start_disk_field'])
   matches[a][condition]=extra
  for r in frag:eval_result(raw,r,'original')
  if len(frag)==2:
   streams=[assembled(r)[r['members'][-1]['start']:r['members'][-1]['stop']]for r in frag]
   b1,b2=streams;assert len(b1)==len(b2)
   audit[name].update(family_bytes=len(b1),family_differing_bytes=sum(x!=y for x,y in zip(b1,b2)))
  audit[name]['padding_changed_cluster_count']=sum(p!=modified[q]for q,p in pg.items())
  filler=analyze('qa-padding',modified)
  for r in frag:eval_result(filler,r,'changed_padding')
  # These are post hoc sensitivity tests, not new disk cases.
  for r in frag:
   others={q for z in frag if z!=r for q in pages(z)}
   solo=analyze('qa-no-sibling',{k:v for k,v in pg.items()if k not in others})
   eval_result(solo,r,'sibling_removed')
  missing={pages(r)[1]for r in frag}
  neg=analyze('qa-essential-page-removed',{k:v for k,v in pg.items()if k not in missing})
  for r in frag:eval_result(neg,r,'required_cluster_removed')
 return audit
if __name__=='__main__':print(json.dumps(run(),indent=1))

