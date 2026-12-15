"""Recompute the numerical tables from retained records, not a new disk run."""
import json,sys,hashlib,collections,statistics
from pathlib import Path
P=Path(__file__).resolve().parent/'实验'
S={'fed':'独立A/Fedora-11-x86_64-Live-KDE.inventory.json','ubu':'独立A/karmic-server-uec-amd64.inventory.json','cent':'外部C/CentOS-6.1-x86_64-LiveCD.gzip-ref.json','f12':'外部C/Fedora-12-x86_64-Live.gzip-ref.json','suse':'外部D/openSUSE-11.4-KDE-LiveCD-x86_64.inventory.json','suse12':'外部D/openSUSE-12.2-KDE-LiveCD-x86_64.inventory.json'}
get=lambda n:json.loads((P/n).read_text('utf-8-sig'))
soft=False
def require(value,s):
 if not value:raise ValueError(s)
E={'deb10':'debian-10-generic-amd64-20220812-1105','fed32':'Fedora-11-i686-Live','kde32':'Fedora-11-i686-Live-KDE','kde12':'Fedora-12-x86_64-Live-KDE','kde1232':'Fedora-12-i686-Live-KDE'}
def truth(tag):
 ref=get(S[tag] if tag in S else '外部E/'+E[tag]+'.inventory.json')
 return {e['runs'][0][0]:e for e in ref['entries']if len(e['runs'])>1}
def runs(p,h):
 if 'jump'in h:return [[p,h['cut']],[p+h['cut']+h['jump'],h['size']-h['cut']]]
 q=p+h['cut']+h['gap1']
 return [[p,h['cut']],[q,h['mid']],[q+h['mid']+h['gap2'],h['suffix']]]
def identity(h):return (h['sha256'],h['output_sha256'],h['size'],h['output_size'])
def flat(seq):return [(r['pos'],sorted(r['hits'],key=lambda x:json.dumps(x,sort_keys=True)))for r in seq]
def check(tag,seq,masks=()):
 ref=truth(tag);same=set();exact=set();wrong=other=aliases=multi=hits=0
 for row in seq:
  p=row['pos'];h0=row['hits'];hits+=len(h0);multi+=len(h0)>1
  for h in h0:
   rr=runs(p,h)
   require(all(not(a<x+n and x<b)for x,n in rr for a,b in masks),'hit in hidden area')
   if p not in ref:other+=1;continue
   if identity(h)!=identity(ref[p]):wrong+=1;continue
   same.add(p)
   if rr==ref[p]['runs']:exact.add(p)
   else:aliases+=1
 require(not(wrong or other),'unmatched content or out-of-cohort hit: '+tag)
 require(len(seq)==len(set(x['pos']for x in seq)),'duplicate positions')
 return dict(files=len(ref),checked_heads=len(seq),hits=hits,content=len(same),physical=len(exact),alternative_same_content=aliases,wrong=wrong,outside=other,multiple=multi),exact
def tally(q,mode=None):
 t=collections.Counter();out=[]
 for row in q['cases']:
  v=row['runs'];require(row['same']and all(b['hits']==v[0]['hits']for b in v),'unequal paths')
  require(sorted(r['mode']for r in v)==sorted(int(c,16)for c in q['order']),'methods missing')
  require(len({r['metrics']['tried']for r in v if not('g1'in q and r['mode']in (4,7))})<=1,'different populations')
  r=v[0]if mode is None else next(b for b in v if b['mode']==mode)
  out.append(dict(pos=row['pos'],hits=r['hits']))
  t.update(r['metrics']);t['wall_ns']+=r['ns']
 return out,dict(t)
def checkfull(q):
 count=q.get('expected',q.get('failed',len(q.get('positions',[]))))
 have=[r['pos']for r in q['cases']]
 require(len(have)==len(set(have)) and len(have)<=count,'duplicate or excess rows')
 if 'positions'in q:require(have==q['positions'][:len(have)],'different seeds')
 return len(have)==count
def study(tag,q,view=None):
 if view is None:
  require(q.get('hash',q.get('sha256'))==get(S[tag])['image_sha256'],'source digest')
 else:require(q['sha256']==view['masked'],'masked digest')
 rows,t=tally(q)
 require(sorted(truth(tag))==[v['pos']for v in rows],tag+' incomplete head coverage')
 require(checkfull(q),'missing records')
 return check(tag,rows,view['masks']if view else ())
def stages():
 result={}
 rec=get('relic_compare.json')
 require(hashlib.sha256((P/'relic128.raw').read_bytes()).hexdigest()=='74fba201ea04e78f7397025392def39c58cc5bfe6911c3daa83c51b2cd7f7dc2','RELIC SHA')
 require(len(rec['relic'])==12 and rec['exact']['naive']['alias']==128,'probe controls')
 for a,b in zip(rec['relic'][::2],rec['relic'][1::2]):
  require({a['mode'],b['mode']}=={3,4} and a['metrics']['checks']==a['metrics']['valid']==len(a['valid'])==1,'probe decisions')
  require(a['metrics']==b['metrics'] and a['valid']==b['valid']and a['metrics']['joins']==958,'RELIC')
 require(all(t['checked'] and t['metrics']['audit_ok']==958 for t in rec['relic'][:2]),'paths not audited')
 result['relic']=rec['relic'][0]['metrics']
 entries=[]
 for file in list(S.values())+['独立A/NetBSD-7.2-amd64.inventory.json']+list(P.glob('数据/*/*inventory.json')):
  items=[x for x in get(file)['entries']if len(x['runs'])>1]
  entries+=items
 result['corpus']=dict(disks=len(S)+1+len(list(P.glob('数据/*/*inventory.json'))),physical=len(entries),data=len({x['sha256']for x in entries}),decoded=len({x['output_sha256']for x in entries}),jumps=sum(len(x['runs'])-1 for x in entries))
 seams=[r for folder in ('seams','加测')for f in (P/folder).glob('*.json')for r in get(f)]
 result['coverage']=dict(collections.Counter(x['status']for x in seams))
 require(len(seams)==result['corpus']['jumps'],'join census')
 result['ffs']=sum(len(get(p)['matches'])for p in (P/'ffs').glob('*.json'))
 dev=get('dev5.json');old=[r for r in dev if r['image']=='RELIC'];dev=[r for r in dev if r['image']!='RELIC']
 hold=get('test5.json');extra=get('extra5.json');new=dev+hold+extra
 result['windows']={}
 def title(r):return r['image'],r['inode'],r['gap'],r['key']
 oracle={title(r):r for f in ['quota_dev','quota_80','quota_extra']for batch in get('复核B/'+f+'.json')['batches']for r in batch['rows']}
 keyed={title(x):x for x in seams if x.get('key')and len(x['window']['native_ix'])>=3}
 require(len(keyed)==len(new) and set(keyed)==set(oracle),'seam population')
 for x in old+new:
  require([statistics.median(t) for t in x['times']]==x['median_ns'] and len(x['times'])==6 and all(len(t)==6 for t in x['times']),'timing rotation')
 for x in new:
  n=keyed[title(x)];h=n['window']
  require(n['sha256']==oracle[title(x)]['file_sha256'] and x['n']==h['n']and x['k']==len(h['native_ix']),'seam join')
 require(len(oracle)==len(new)and {title(r)for r in new}==set(oracle),'quota keys')
 remaining=[r for r in new if not(oracle[title(r)]['matched']==1 and oracle[title(r)]['includes_truth'])]
 for group,r in [('RELIC',old),('dev',dev),('hold',hold),('extra',extra),('all_new',new),('not_pruned_by_length',remaining)]:
  result['windows'][group]=dict(groups=len(r),histories=sum(x['k']for x in r),verified_output_bytes=sum(x['k']*x['n']for x in r),earlier=sum(x['counts'][3][2]<x['counts'][2][2]for x in r),shadow=[sum(x['counts'][m][2]for x in r)for m in (1,2,3)],sum_median_ms=[round(sum(x['median_ns'][m]for x in r)/1e6,3)for m in range(6)])
 fix=get('fix51.json');require(fix['zero']==18,'empty blocks')
 before={title(x):x for x in old+dev+hold}
 require({title(x)for x in fix['rows']}==set(before)and all(x['hash']==before[title(x)]['hash']for x in fix['rows']),'revision mismatched')
 for name,group in [('all_new',new),('not_pruned_by_length',remaining)]:
  result['windows'][name].update(physical=len({(r['image'],r['inode'])for r in group}),disks=len({r['image']for r in group}),data=len({keyed[title(r)]['sha256']for r in group}))
 result['quota_cost']=dict(bounded=sum(x['bounded_input']for x in oracle.values()),extended=sum(x['observed']['fetched']for x in oracle.values()),short_unique=sum(x['bounded']and x['matched']==1 and x['includes_truth']for x in oracle.values()))
 result['real_pair_usable']=sum('8'not in r['unavailable']for r in fix['rows'])
 result['preexisting_filtern']=sum(r['native']for r in oracle.values())
 result['length_ref_only']=sum(r['oracle_N']for r in oracle.values())
 result['length_from_disk']=sum(r['matched']==1 and r['includes_truth']for r in oracle.values())
 result['single']={};result['two']={};result['nondirectory']={}
 for tag in S:
  raw=tag in ('suse','suse12');one='challenge/'+tag+'_one.json'if raw else tag+'61.json'
  s=get(one);v,ok=study(tag,s)
  v['work']={m:tally(s,int(m))[1]for m in s['order']}
  if tag in ('fed','ubu','suse','suse12'):
   baseline=get('challenge/'+tag+'_plain.json'if raw else tag+'6.json')
   if checkfull(baseline):
    require(flat(tally(s)[0])==flat(tally(baseline)[0]),'single standard comparison')
    require([r['runs'][0]['metrics']['tried']for r in s['cases']]==[r['runs'][0]['metrics']['tried']for r in baseline['cases']],'unequal single')
    v['work'].update({m:tally(baseline,int(m))[1]for m in baseline['order']if m not in v['work']})
   elif not soft:raise ValueError('incomplete single stock baseline')
  result['single'][tag]=v
  wide=get('challenge/'+tag+'_two.json'if raw else 'expand/'+tag+'.json')
  if checkfull(wide):
   t,ok2=study(tag,wide)
   require(all(row['same_population']for row in wide['cases']),'two population')
   t['work']={m:tally(wide,int(m))[1]for m in wide['order']}
   combined=collections.defaultdict(list)
   for g in [s,wide]:
    for entry in tally(g)[0]:combined[entry['pos']].extend(entry['hits'])
   t['both_unique']=sum(len(x)==1 for x in combined.values())
   t['both_any']=sum(bool(x)for x in combined.values())
   t['new_physical']=len(ok2-ok);result['two'][tag]=t
  elif not soft:raise ValueError('partial two-gap set')
  if raw:continue
  s16=get(tag+'61x.json');long=get(tag+'8.json')
  require(long['digest']==s16['sha256'],'long source')
  require(len(long['experiments'])==2 and flat(long['experiments'][0]['cases'])==flat(long['experiments'][1]['cases']),'gates')
  a,z=study(tag,s16);b,u=check(tag,long['experiments'][0]['cases'])
  result['nondirectory'][tag]=dict(single16=a,anchor=b,uniquefiles=len(z|u|ok2))
 result['masked']={}
 residual={x['image']:x for x in get('ext/remnants/residual.json')['volumes']}
 for tag in ['fed','cent','f12']:
  folder=P/'mask'/tag;view=get(folder/'fast_view.json');fast=get(folder/'fast.json')
  require(view['original']==get(S[tag])['image_sha256'],'original view')
  a,one=study(tag,fast,view);masks=view['masks']
  ctrl=get(folder/'plain.json')
  eq=checkfull(ctrl)
  if eq:
   require(ctrl['sha256']==view['masked']and flat(tally(ctrl)[0])==flat(tally(fast)[0]),'masked baseline differs')
   require([r['runs'][0]['metrics']['tried']for r in fast['cases']]==[r['runs'][0]['metrics']['tried']for r in ctrl['cases']],'mask population mismatch')
  elif not soft:raise ValueError('incomplete mask '+tag)
  two=set()
  if len(one)!=len(truth(tag)):
   double=get(folder/'double.json')
   require(checkfull(double)and double['src']==hashlib.sha256((folder/'fast.json').read_bytes()).hexdigest(),'masked second pass')
   require([r['pos']for r in double['cases']]==[r['pos']for r in fast['cases']if not r['runs'][0]['hits']],'mask cuts')
   _,two=check(tag,tally(double)[0],masks)
  long=get(folder/'long.json');require(long['digest']==view['masked'],'mask anchor digest')
  require(len(long['experiments'])==2 and flat(long['experiments'][0]['cases'])==flat(long['experiments'][1]['cases']),'masked long comparison')
  require([r['pos']for r in long['experiments'][0]['cases']]==[r['pos']for r in fast['cases']if not r['runs'][0]['hits']],'mask tail heads')
  _,back=check(tag,long['experiments'][0]['cases'],masks)
  meta=set(residual[view['image']]['correct_starts']);combined=one|two|back
  result['masked'][tag]=dict(hidden=view['bytes'],standard_equal=eq,matched=len(one),double=len(two),back=len(back),payload=len(combined),meta=len(meta),all=len(combined|meta),increment=len(combined-meta),additional_to_ordinary=len(combined-(meta|one)),extra_due_two=len(two-(meta|one|back)),single_work=tally(fast)[1],ordinary_work=tally(ctrl)[1],multi_seconds=view['double_s'],anchor_seconds=view['bitscan_s']+view['bridge_s_both'])
 result['stages']={}
 cases=get('fed7.json')
 def signatures(rows):
  return [(p,[(x['cut'],x['gap1'],x['mid'],x['gap2'],x['suffix'],x['sha256'],x['output_sha256'])for x in v])for p,v in flat(rows)]
 base=signatures(tally(cases)[0])
 for pattern in ('fed7.json','fed7small.json','fed9*.json','fed10*.json','fed11.json','fed12_*.json'):
  group=collections.defaultdict(list);files=sorted(P.glob(pattern));require(files,'missing '+pattern)
  for p in files:
   a=get(p);require(checkfull(a)and a['src']==hashlib.sha256((P/'fed61.json').read_bytes()).hexdigest(),'seed')
   for m in a['order']:
    rows,stats=tally(a,int(m))
    if 'small'not in pattern:require(signatures(rows)==base,'paths '+p.name)
    group[m].append(stats)
  result['stages'][pattern]={m:{k:statistics.median(x[k]for x in v)for k in v[0]}for m,v in group.items()}
 if (P/'stock.json').is_file():
  ss=get('stock.json')
  require(ss['input']==get(S['fed'])['image_sha256'],'disk hash')
  require(ss['complete'] is True,'incomplete full enumeration')
  if ss['complete']:
   require(len(base)==len(set(p for p,_ in base))==12 and all(x['tasks']==2048 for x in ss['cases']),'per-head enumeration')
   require(ss['id']==hashlib.sha256((P/'next/plain.dll').read_bytes()+(P/'fed61.json').read_bytes()).hexdigest(),'stock id')
   require(ss['done']==ss['jobs']==len(base)*16*128,'task count')
   require([(x['pos'],sorted(tuple(v)for v in x['hits']))for x in ss['cases']]==[(p,sorted(v))for p,v in base],'stock paths')
   require([x['work'][2]for x in ss['cases']]==[x['runs'][0]['metrics']['tried']for x in cases['cases']],'stock scope')
  result['stock']=dict(complete=ss['complete'],jobs=ss['done'],trials=sum(x['work'][2]for x in ss['cases']),hits=sum(len(x['hits'])for x in ss['cases']),bytes_decoded=sum(x['work'][4]for x in ss['cases']))
 elif not soft:raise ValueError('missing full enumeration')
 result['deferred']={}
 for tag in S:
  file=P/'deferred'/(tag+'.json')
  if soft and (not file.exists()or not checkfull(get(file))):continue
  z=get(file)
  require(checkfull(z) and all(r['same_population']for r in z['cases']),'Cohort sizes')
  first=get('expand/'+tag+'.json'if not tag.startswith('suse')else'challenge/'+tag+'_two.json')
  require(z['hash']==get(S[tag])['image_sha256']and z['parameters']==first['parameters'] and [r['runs'][0]['metrics']['tried']for r in first['cases']]==[r['runs'][0]['metrics']['tried']for r in z['cases']],'deferred scopes')
  require(flat(tally(first)[0])==flat(tally(z)[0]),'deferred hits')
  result['deferred'][tag]={m:tally(z,int(m,16))[1]for m in z['order']}
 for version,k in [(9,'phase'),(10,'envelope'),(11,'hop'),(12,'bounds'),(13,'defer'),(14,'batch14')]:
  j=get('边界%d/verified_%s.json'%(version,k));require(j['passed'],'boundary '+k)
  for name,h in j['engine'].items():require(hashlib.sha256((P/'next'/name).read_bytes()).hexdigest()==h,'engine '+name)
  for nm,count in [('controls',152),('precision',611),('fedora',3)]+([('gate',221)]if 'gate'in j else []):
   require(len(j[nm])==count and all(r['passed']and all(z['passed']for z in r['results'])for r in j[nm]),'fixture '+nm)
 result['batch']={}
 for tag in ['fed','fedall','ubu','suse','suse12']:
  f=P/'batch'/(tag+'.json')
  if soft and (not f.exists()or not checkfull(get(f))):continue
  z=get(f);require(checkfull(z),'batch partial')
  if tag=='fed':require(signatures(tally(z)[0])==base,'batch paths')
  else:
   e='fed'if tag=='fedall'else tag
   first=get('expand/'+e+'.json'if not e.startswith('suse')else'challenge/'+e+'_two.json')
   require(flat(tally(first)[0])==flat(tally(z)[0])and first['parameters']==z['parameters']and first['hash']==z['hash'],'batch replay')
  require(all(len({(m['metrics']['requests'],m['metrics']['hop_tokens'])for m in row['runs'] if m['mode']in(11,13,14)})==1 for row in z['cases']),'max-H vs resume')
  result['batch'][tag]={m:tally(z,int(m,16))[1]for m in z['order']}
 require(get('边界7/verified.json')['all_passed']and not get('边界6/boundary_f11.json')['summary']['mismatches'],'older boundary')
 tests=get('resume_cases.json')
 require(len(tests)==10 and all(r['hits']==1-r['corrupt']and r['geo']==6 and r['methods']['batch14']['11']['resumed']>0 for r in tests)and any(r['methods']['defer']['11']['resumed']==2 for r in tests),'warm branch')
 result['bit']={}
 bit=get('bit16.json')
 require(len(bit['tests'])==36 and len(bit['rows'])==len(new)+len(old),'bit fixtures')
 same={title(r):r for r in new+old}
 require({title(r)for r in bit['rows']}==set(same),'bit cohort')
 for x in bit['rows']:
  b=same[title(x)]
  require(x['k']==b['k']and x['n']==b['n'] and x['varying']==b['counts'][3][5] and x['possible']==x['k']*(x['k']-1)//2 and x['fixed']+x['varying']==x['n']and x['median']==[statistics.median(a)for a in x['times']],'bit statistics')
 for name,group in [('all_new',new),('not_pruned_by_length',remaining),('old',old)]:
  keys={title(x)for x in group}
  rows=[x for x in bit['rows']if title(x)in keys]
  y={key:sum(x[key]for x in rows)for key in 'copied n varying varying_bits partial pair0_bytes pair0_bits best_bytes best_bits possible fixed'.split()}
  y.update(groups=len(rows),no_pair_bytes=sum(not r['sufficient_bytes']for r in rows),no_pair_bits=sum(not r['sufficient_bits']for r in rows),times_ms=[round(sum(x['median'][i]for x in rows)/1e6,3)for i in range(5)])
  result['bit'][name]=y
 et=list((P/'外部E').glob('*.inventory.json'))
 require(len(et)==8,'scope E')
 extra_entries=[r for p in et for r in get(p)['entries']if len(r['runs'])>1]
 oldh={e['sha256']for e in entries};eall=entries+extra_entries
 result['pool']=dict(physical=len(eall),data=len({r['sha256']for r in eall}),decoded=len({r['output_sha256']for r in eall}),jumps=sum(len(r['runs'])-1 for r in eall),overlap=len(oldh&{r['sha256']for r in extra_entries}))
 require(len(extra_entries)==116 and len(entries)==418,'pool')
 result['external']={}
 for tag in E:
  name='field15/'+tag
  path=P/(name+'_long.json')
  require(path.exists(),'missing E path')
  src=P/(name+'_one.json');one=get(src)
  require(checkfull(one)and [r['pos']for r in one['cases']]==sorted(truth(tag))and one['sha256']==get('外部E/'+E[tag]+'.inventory.json')['image_sha256'],'E heads '+tag)
  single,matched=check(tag,tally(one)[0]);unresolved=[x['pos']for x in one['cases']if not x['runs'][0]['hits']]
  s=[];dual=set()
  if unresolved:
   zz=get(name+'_two.json')
   require(checkfull(zz) and zz['positions']==unresolved and zz['src']==hashlib.sha256(src.read_bytes()).hexdigest(),'E double')
   s=tally(zz)[0];_,dual=check(tag,s)
  elif tag!='fed32':raise ValueError('unexpected full E')
  ll=get(path)
  require(ll['digest']==one['sha256'] and len(ll['experiments'])==2 and flat(ll['experiments'][0]['cases'])==flat(ll['experiments'][1]['cases']),'E long '+tag)
  y=ll['experiments'][0]['cases'];require([r['pos']for r in y]==unresolved,'E long starts')
  _,back=check(tag,y)
  aa=collections.defaultdict(list)
  for r in tally(one)[0]+s+y:aa[r['pos']].extend(r['hits'])
  result['external'][tag]=dict(files=len(aa),single=len(matched),two=len(dual),back=len(back),exact=len(matched|dual|back),multiple=sum(len(x)>1 for x in aa.values()),missing=sorted(set(truth(tag))-(matched|dual|back)))
  if tag=='kde12':
   ss=get(name+'_stock.json')
   require(ss['input']==one['sha256'] and ss['complete']is True and ss['done']==ss['jobs']==2048*7 and ss['id']==hashlib.sha256((P/'next/plain.dll').read_bytes()+src.read_bytes()).hexdigest(),'E stock coverage')
   require([(x['pos'],sorted(tuple(v)for v in x['hits']))for x in ss['cases']]==signatures(s),'E stock')
   require([x['work'][2]for x in ss['cases']]==[x['runs'][0]['metrics']['tried']for x in zz['cases']],'E enumerated')
   result['external'][tag]['stock_trials']=sum(x['work'][2]for x in ss['cases'])
 result['no_size']={}
 for tag in ['deb','fed','f12']:
  file='noisize/'+tag+'.json';pj=P/('noisize/'+tag+'_proj.json')
  require(pj.is_file(),'missing CRC evidence')
  a=get(file);v=get(pj);label='deb10' if tag=='deb'else tag
  ref=get('field15/deb10_one.json' if tag=='deb'else tag+'61.json')
  require(a['heads']==[r['pos']for r in ref['cases']if not r['runs'][0]['hits']]and a['sha']==v['sha']==ref['sha256'],'crc inputs')
  require(len(a['rows'])==v['computed']==v['population']==len(a['heads'])*len(a['tails'])and all(a['rows']),'trace completion')
  nz={i:r for i,r in enumerate(a['rows'])if r['k']};t=len(a['tails'])
  require(all(r['idx']==i%t and r['pos']==a['heads'][i//t]and r['counts'][3]==r['k']+r['counts'][2] for i,r in enumerate(a['rows'])),'trace positions')
  require(sorted(nz)==[r['row']for r in v['rows']],'projection completeness')
  dist=[];compact=[]
  for j in v['rows']:
   r=nz[j['row']];tail=a['tails'][r['idx']]
   require(j['archive_checks']==r['stock'] and j['k']==r['k'] and j['n']==tail['out']and j['n']==j['fixed']+j['variable'] and j['metrics'][0][:5]==j['metrics'][1][:5],'CRC vector '+tag)
   for h in r['crc_hits']:
    if h['full']:
     require(r['pos'] in truth(label)and runs(r['pos'],h)==truth(label)[r['pos']]['runs'] and identity(h)==identity(truth(label)[r['pos']]),'CRC provenance')
     correct=True
    else:correct=False
    compact.append(dict(row=j['row'],true_path=correct,events=j['k'],n=j['n'],fixed=j['fixed'],partial=j['partial'],varying=j['variable'],bits=j['variable_bits'],metrics=j['metrics']))
   dist.append(j['all_outputs'])
  result['no_size'][tag]=dict(head_pairs=len(a['rows']),met=len(nz),short=sum(r['counts'][2]for r in a['rows']),events=sum(r['k']for r in nz.values()),expanded=sum(dist),hits=compact,probe_ns=sum(sum(j['metrics'][0][5:8])for j in v['rows']),marker_ns=sum(sum(j['metrics'][1][5:8])for j in v['rows']))
 require(len(get('fixture17.json'))==32,'CRC fixtures')
 require(len(get('fixture20.json'))==33 and len(get('fixture21.json'))==36,'tail limits')
 for tag,stats in result['no_size'].items():
  def take(k):return get('noisize/'+tag+'_'+k+'.json')
  a=get('noisize/'+tag+'.json')
  proj=take('proj');expected={x['row']:x for x in proj['rows']}
  one=take('dedup');pf=take('profile');i=one['index'];c=one['control']
  require(one['trace']==pf['trace']==a['rows'][i]['sha']and c['vector']==expected[i]['archive_checks']and c['k']==expected[i]['k']and i==stats['hits'][0]['row']and len(stats['hits'])==1 and stats['hits'][0]['true_path'],'duplicate control')
  require(len(pf['methods'])==16 and all(r['crc']==c['vector']and r['bound_sha']==expected[i]['bounds']for r in pf['methods']),'wide projection')
  stats['unique_windows']=c['classes'];stats['dedup_s']=round(c['group_s']+c['compute_s'],4)
  for fn,rounds,engine in [('fusion',4,'fused20'),('unknown',2,'unknown21')]:
   q=take(fn)
   require(q['source']==proj['sha'] and q['engine']==hashlib.sha256((P/'next'/(engine+'.dll')).read_bytes()).hexdigest(),'fused binary')
   require([row['row']for row in q['rows']]==list(expected),'fused completeness')
   for row in q['rows']:
    r=expected[row['row']];z=a['rows'][row['row']];tail=a['tails'][z['idx']]
    require(r['n']==row['n']and r['k']==row['k'] and row['bounds']==r['bounds'] and row['crc']==r['archive_checks'],'differential match')
    require(sorted((v['turn'],v['mode'])for v in row['scores'])==[(a0,b)for a0 in range(rounds)for b in range(4)],'rotation')
    for v in row['scores']:
     s=v['stats']
     require(s[:2]==r['metrics'][0][:2] and s[2]==s[1]*(128 if v['mode']<2 else 1024),'active coefficients')
     if fn=='unknown':require(s[7:]==[tail['out'],tail['end']-8-tail['a']//8],'length recovered')
    if row['row']==i:stats[fn+'_ms']=[round(statistics.median(sum(x['stats'][3:7])for x in row['scores'] if x['mode']==m)/1e6,3)for m in range(4)]
  er=take('erase');g=take('merge')
  require(er['sha']==g['sha']==a['sha']and [x['row']for x in er['rows']]==g['groups']==list(expected),'cross-anchor')
  require(all(r['flip']==0 and r['adler']==expected[r['row']]['n']-expected[r['row']]['metrics'][0][0]for r in er['rows']),'adverse bit')
  hits=[(x,h)for x in er['rows'] for h in x['hits']]
  require(len(hits)==1 and hits[0][0]['row']==i,'trailer repair')
  case,h=hits[0];e=truth(tag if tag!='deb'else'deb10')[case['head']]
  require((h['compressed'],h['output'],h['size'],h['n'])==identity(e) and h['physical']==e['runs'] and h['negative']==[True]*4,'no size independent check')
  stats['relative_end']=g
  stats['gain_bits']=case['gain_bits'];stats['gain_bytes']=case['gain_bytes']
 retry=get('field15/kde32_extended.json');targets=result['external']['kde32']['missing']
 require(checkfull(retry) and [x['pos']for x in retry['cases']]==targets,'E extension')
 info,extended=check('kde32',tally(retry)[0])
 require(set(targets)==extended and not info['multiple'],'E retries')
 result['retry']=dict(targets=len(targets),tried=tally(retry)[1]['tried'])
 match=get('四段18/matched.json');b=get('四段18/baseline_all.json')
 require(match['passed'] and b['passed'] and len(match['tests'])==61 and all(x['passed']for x in match['tests']),'four pieces')
 require(match['case']['metrics']['terminal_choices']==b['metrics']['tested']==13528064 and match['case']['hits']==b['hits']and len(b['hits'])==1,'stock 4')
 f=b['hits'][0];p0=b['pos'];target=truth('kde12')[p0]
 require(result['external']['kde12']['missing']==[p0]and f['runs']==target['runs']and identity(f)==identity(target),'E four')
 result['four']=dict(geometric=b['geometric'],moves=b['metrics']['tested'],hits=1)
 result['alignment']=get('alignment.json')['summary']
 risk=get('alignment.json');observed=get('sector23.json')
 require(len(risk['rows'])==len(observed['rows'])==risk['n']==534,'sector cohort')
 require(len({(r['image'],r['p'])for r in observed['rows']})==534,'sector duplicates')
 for ref,case in zip(risk['rows'],observed['rows']):
  require(ref['p']==case['p']and Path(case['image']).stem==ref['file'],'sector pairing')
  for tag in ['512','4096']:
   require(ref[tag]['lost']==case[tag]['lost']and ref[tag]['footer_only']==case[tag]['complete']==case[tag].get('verified',False),'sector agreement')
   if case[tag]['complete']:require((case[tag]['crc_bytes']==4)==ref[tag]['only_size'],'intact crc bytes')
 for tag,v in result['alignment'].items():
  for metric in ['only_size','exactly_size','footer_only']:
   require(v[metric]==sum(r[tag][metric]for r in risk['rows']),'sector frequency')
  require(v['compressed_affected']+v['footer_only']==534 and v['footer_only']==observed['count']['repair_'+tag],'footer count')
 for tag,j in result['no_size'].items():
  conflicts=get('noisize/'+tag+'_conflicts.json')
  require([r['row']for r in conflicts['rows']]==j['relative_end']['groups'],'conflict visibility')
  require(sum(r['target_count']for r in conflicts['rows'])==1 and sum(r['k']for r in conflicts['rows'])==j['events'],'counts at target')
  coll=[h for r in conflicts['rows']for h in r['multiple_sizes']]
  require(all(not h['is_target']and len({e['n']for e in h['proof']})>1 for h in coll),'collision control')
  j['mixed_lengths']=len(coll)
 require([result['no_size'][name]['mixed_lengths'] for name in ['deb','fed','f12']]==[3,0,0],'collision count')
 return result
def integrity():
 root=P.parent
 raw=(root/'实验版本.json').read_bytes()
 require(hashlib.sha256(raw).hexdigest()=='bc2bd02edd80c71d84e9f935e2a68d4613993ca5d2a6a1323505f8d696d3e296','实验版本清单有变化')
 expected=json.loads(raw)
 for name,h in expected.items():
  with (root/name).open('rb')as file:
   require(hashlib.file_digest(file,'sha256').hexdigest()==h,'版本有变化：'+name)
 return len(expected)
def verify():
 count=integrity()
 sys.dont_write_bytecode=True
 sys.path.insert(0,str(P.parent/'补测25'))
 import partial25 as parts
 t=parts.count(parts.P/'摘要')
 require(t==parts.read(parts.P/'摘要/results.json')==parts.read(parts.P/'trace25.json'),'补测数量')
 times=parts.read(parts.P/'kernel.json')
 paths=parts.read(parts.P/'paths.json')
 require(len(times)==12 and len(paths)==17,'补测样本')
 for z in range(1,4):
  expected={r['slot']:r['size_matches'][z] for r in t['groups']if r['size_matches'][z]}
  obs=[r for r in times if r['octets']==z]
  require(len(obs)==len(expected) and {r['tag']:r['k']for r in obs}==expected,'分组计数')
  require(sum(r['classes']for r in obs)==[96,46,4][z-1] and all(0<r['classes']<=r['k']and len(r['ns'])==4 and all(len(u)==4 and min(u)>0 for u in r['ns'])for r in obs),'计时边界')
 require({k:len(v)for k,v in paths.items()}=={r['slot']:r['size_matches'][1]for r in t['groups']},'原盘重放')
 require(len(parts.read(parts.P/'direct.json'))==len(parts.read(parts.P/'metadata.json'))==534,'分配记录')
 for v in parts.read(parts.P/'adler.json'):
  w=next(a for a in get('noisize/'+v['name']+'_erase.json')['rows']if a['row']==v['row'])
  require((v['baseline'],v['new_bytes'],v['new_bits'])==(w['adler'],w['gain_bytes'],w['gain_bits']),'零一基线')
 stats=stages()
 require(json.loads(json.dumps(stats,ensure_ascii=False))==json.loads((P.parent/'数字总表.json').read_text('utf8')),'重算与数字总表不符')
 print('版本校验通过：',count,'项，重算与数字总表相符。')
 return stats
if __name__=='__main__':
 import os
 stats=verify()
 if len(sys.argv)>1:
  dst=Path(sys.argv[1])
  if dst.exists():raise SystemExit('请选择不存在的新文件名。')
  with dst.open('x',encoding='utf8')as f:json.dump(stats,f,indent=1,ensure_ascii=False)
 else:
  print(json.dumps({k:stats[k]for k in ('corpus','coverage','windows','length_from_disk')},indent=1))
  print('记录核对通过。这里只重算已存结果，不是重新运行原盘。')
  print('21 份资料：',stats['pool'])
  print('普通法核对：',stats['stock']['trials'],stats['external']['kde12']['stock_trials'],stats['four']['moves'])
  print('撤去长度筛选后候选数：',sum(row['events']for row in stats['no_size'].values()))
  print('末单元不可读：',stats['alignment'])
