"""Check the stored EB18 records only. No image needed; optional image recheck."""
from control import *
import argparse,statistics,collections

def verify(home,seed,e,img):
 def digest(p):return sha(p.read_bytes())
 def read(f):return load(HERE/f)
 def hashes(where,table):
  for name,want in table.items():
   check(Path(name).name==name and digest(where/name)==want,'file changed: '+name)
 original=read('paths.json');grading=read('grade.json')
 source=digest(HERE/'paths.json')
 disk,heads,up=seeds(seed)
 check(len(heads)==1 and heads==original['heads']and original['source']==up and original['sha256']==disk,'source identity')
 one,two,long=[load(seed/('kde12_'+tag+'.json'))for tag in ['one','two','long']]
 a,b=[{q['pos']for q in rec['cases']if q['runs'][0]['hits']}for rec in (one,two)]
 c={q['pos']for q in long['experiments'][0]['cases']if q['hits']}
 check((len(one['cases']),len(a),len(b),len(c),len(a|b|c))==(20,13,3,3,19),'upstream totals')
 p,k,s=original['limits']
 check((p,k,s)==(16,64,262144)and [r['pos']for r in original['cases']]==heads,'geometry')
 r=original['cases'][0];hits=r['hits']
 check(len(hits)==1 and original['mode']==14,'hit count')
 hashes(home,original['engine'])
 check(digest(HERE/'four.py')==original['self_sha256'] and grading['passed']and grading['source']==source and digest(HERE/'control.py')==grading['checker'],'version')
 ref=e/(Path(original['image']).stem+'.inventory.json')
 check(digest(ref)==grading['inventory'],'inventory')
 inventory=load(ref)
 check(inventory['image_sha256']==disk,'disk')
 obs,=[v for v in inventory['entries']if v['runs'][0][0]==heads[0]]
 check(all(hits[0][x]==obs[x]for x in ('runs','size','output_size','sha256','output_sha256')),'file tuple')
 check(grading['grade']==[dict(pos=heads[0],name=obs['name'],paths=1,correct_runs=1,equal_bytes=1)],'grading')
 check(len(r['calls'])==r['metrics']['calls'] and sum(v[2]for v in r['calls'])==r['metrics']['eb14_trial_count_including_excess'] and sum(v[3]for v in r['calls'])==r['metrics']['eb14_outputs'],'first pass')
 if img:
  with img.open('rb')as f:check(hashlib.file_digest(f,'sha256').hexdigest()==disk,'image identity')
  pos,raw=capture(img,seed,original)
  check(grade(original,ref,raw,img)==grading['grade'],'image bytes')
 fixture=read('boundaries.json');tight=read('matched.json')
 hashes(HERE,fixture['files']);hashes(HERE,tight['inputs'])
 check(fixture['engine']==tight['version']==original['engine']and tight['source']==source,'versions')
 check(fixture['passed']and tight['passed']and len(tight['tests'])==fixture['tests']==len(fixture['rows'])==61,'fixtures')
 check(sum(x['physical_trials']for x in fixture['rows'])==fixture['tested']==2996 and sum(x['positive']for x in fixture['rows'])==25,'physical counts')
 check(all(a['same']and b['passed']and (a['name'],a['physical_trials'],a['positive'])==(b['name'],b['geometric'],b['hits'])for a,b in zip(fixture['rows'],tight['tests'])),'fixture agreement')
 final=tight['case'];mat=tight['matrices']
 check(final['hits']==hits and final['pos']==heads[0] and final['band_sha256']==r['band_sha256'],'exact hits')
 check(len(mat)==len(final['calls'])==len(r['calls'])==218 and len({tuple(t[:2])for t in r['calls']})==218,'matrix count')
 check(all(v[:2]==w[:2] and w[2]==x[2]==k*x[1]for v,w,x in zip(r['calls'],final['calls'],mat)),'prefix counts')
 m=final['metrics'];check(m['full_third_edges']==sum(x[1]for x in mat)and m['terminal_choices']==sum(x[2]for x in mat),'prefix totals')
 base=read('baseline_all.json')
 check(base['passed'] and base['source']==source and base['exe']==digest(HERE/'baseline.exe') and base['runner']==digest(HERE/'all32.py')and base['hits']==hits,'baseline outputs')
 check(set(base['files'])=={'sample%02d.json'%j for j in range(32)},'32 residue classes')
 hashes(HERE,base['files']);chunks=[];combined=[];stats=collections.Counter()
 for j in range(32):
  q=read('sample%02d.json'%j)
  check(q['passed']and q['modulus']==32 and q['r']==j and q['limits']==[p,k,s] and q['pos']==heads[0] and q['band']==r['band_sha256'] and q['source']==source and q['exe']==base['exe'],'scope')
  z=q['metrics'];check(z['tested']==k*z['selected_edges']and z['accepted']==len(q['hits']) and q['geometric']==geometric(p,k)//32,'class count')
  check(all(((h['runs'][1][0]-sum(h['runs'][0]))//G-1)%32==j for h in q['hits']),'class path')
  check(all(z[x]==base['metrics'][x]for x in KEYS[:7]),'fixed prefix')
  stats.update({x:z[x]for x in KEYS[7:]})
  chunks.append(q);combined+=q['hits']
 check(all(v==base['metrics'][x]for x,v in stats.items()) and sum(x['geometric']for x in chunks)==base['geometric']==geometric(p,k),'class totals')
 check(combined==hits and stats['tested']==m['terminal_choices']==base['metrics']['viable_trials']==13528064 and stats['selected_edges']==m['full_third_edges']==base['metrics']['third_edges']==211376,'terminal coverage')
 check(stats['consumed']==484401665536 and stats['emitted']==839947929748,'terminal byte totals')
 check(m['first_jumps']==base['metrics']['first_jumps']==448 and m['calls']==base['metrics']['first_kept']==218,'initial prefixes')
 check(r['metrics']['eb14_trial_count_including_excess']==25957056,'unrestricted total')
 print('完整记录一致：1 个输入头，211376 个可达前三段组合，13528064 个尾段位置，1 条真路径。')
 print('构造边界 61 项，物理组合 2996 种。')
 if img:print('整盘摘要、归档字节、解压长度与摘要、物理位置均复核一致。')
 else:print('本次仅重算已存记录，未重读原盘。')
 timings={}
 for j in range(3):
  doc=read('round%d.json'%j)
  check(doc['turn']==j and doc['source']==source and doc['passed']and doc['tests']==61 and doc['hits']==hits and doc['engine']==original['engine'],'ablation')
  hashes(HERE,doc['inputs'])
  methods=doc['methods']
  check(methods==[0,1,2,8,10,11,12,13,14]and len(doc['rows'])==218,'ablation rows')
  sums={m:collections.Counter()for m in methods}
  for i,(row,matrix) in enumerate(zip(doc['rows'],mat)):
   shift=(i+j*4)%9
   check([a['mode']for a in row]==methods[shift:]+methods[:shift],'rotation')
   for a in row:
    check(a['tried']==matrix[2]and a['loads']+a['replays']==a['tried'],'candidate scope')
    sums[a['mode']].update({x:v for x,v in a.items()if x!='mode'})
  for mode,t in sums.items():
   check(dict(t)==doc['totals'][str(mode)],'ablation totals')
   check((t['replays'],t['loads'],t['replayCount'],t['done'])==(2240,13525824,1,1),'recheck counts')
   if mode:check(t['hop_tokens']==(1211066189 if mode==1 else 222496681),'page work')
   check(t['resumed']==0,'unexpected resumption')
   timings.setdefault(mode,[]).append((t['ns']/1e9,t['cpu_ns']/1e9,t['hop_tokens'],t['resumed']))
 for mode,seq in timings.items():
  check(len(set(row[2:]for row in seq))==1,'work drift')
  print('方式',mode, '三轮耗时中位数/CPU 秒',*[round(statistics.median(v),3)for v in list(zip(*seq))[:2]],'页命令与重访次数',*seq[0][2:])
if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--home',type=Path,default=HERE.parent/'next')
 parser.add_argument('--seed',type=Path,default=HERE.parent/'field15')
 parser.add_argument('--reference',type=Path,default=HERE.parent/'外部E')
 parser.add_argument('--image',type=Path)
 args=parser.parse_args()
 verify(args.home,args.seed,args.reference,args.image)