from pathlib import Path
import json,collections,statistics,hashlib
R=Path(__file__).resolve().parent
folder=R/'实测'
def load(n):return list(map(json.loads,(folder/(n+'.jsonl')).read_text('utf8').splitlines()))
def run():
 for n,key in [('冻结方案','frozen'),('外检冻结','frozen'),('切点冻结','sha'),('双缺口冻结','sha')]:
  a=json.loads((folder/(n+'.json')).read_text('utf8'))
  for p,h in a[key].items():assert hashlib.sha256((R/'程序'/p).read_bytes()).hexdigest()==h,(p,n)
 X=[];total=collections.Counter()
 for tag in ('focal-noble','deb12-deb13','deb10-pi','op','fresh'):
  data=load('F1-'+tag)
  assert len({x['sha'] for x in data})==len(data)
  assert all(x['cases']==4 for x in data)
  u={(x['sha'],y['c'])for x in data for y in x['hits']if y['exact']}
  unknown={(x['sha'],y['c'])for x in data for y in x['hits']if y['exact'] and y['unseen']}
  raw=load('反证-'+tag);assert {(x['sha'],x['c'])for x in raw}==unknown
  X.extend(raw)
  print('单缺口',tag,len(data),4*len(data),len(u),len(unknown),len({x for x,c in unknown}),sum(not y['exact']for x in data for y in x['hits']))
  if tag=='fresh':
   Y={(x['sha'],c)for x in data for c,a,b,d,w in x['baseline']if a or b or d}
   T={(x['sha'],c)for x in load('文本强对照')for c,n,name,dt in x['trials']if name}
   print('旧法/旧法加F1/扩充规则/再加F1/剩余',len(Y),len(Y|u),len(Y|T),len(Y|T|u),len(u-Y-T))
   for x in raw:
    if (x['sha'],x['c'])not in Y|T:print(x['path'],x['c'],x['delta'])
 print('非连续旧明文位置、目标数、至少2切点',len({(x['sha'],x['c'])for x in X}),len({x['sha']for x in X}),len({(x['sha'],x['c']) for x in X if not x['single_le2']}))
 for tag in ('fresh','focal-noble'):
  a=load('F2-'+tag);b=load('顺序-'+tag)
  assert [(x['sha'],x['offsets'])for x in a]==[(x['sha'],x['offsets'])for x in b]
  pairs={(r['sha'],c)for r in a for c in r['offsets']}
  u={(r['sha'],y['cuts'][0])for r in a for y in r['hits']if y['exact']}
  wins={(r['sha'],c)for r in b for c,n in r['wins']}
  print('双缺口/总数/双/常规/并集',tag,len(pairs),len(u),len(wins),len(wins|u))
 g=load('闭环');t=load('F4');s=load('等价强对照');d=load('原生重放')
 assert all(q['ok']for r in g for q in r['hits'])
 assert len(t)==len(s)==len(d)==31
 hit={(r['tag'],r['sha'],tuple(r['cuts']))for r in g if r['hits']}
 assert hit=={(r['tag'],r['sha'],tuple(r['cuts'])) for r in t}
 for i,j,k in zip(t,s,d):
  assert (i['tag'],i['sha'],i['cuts'])==(j['tag'],j['sha'],j['offsets'])==(k['tag'],k['sha'],k['cuts'])
 print('复测',len(g),len(hit),len({r['sha']for r in t}),sum(r['events']for r in t))
 print('分支/改派/拒绝',sum((collections.Counter(r['stats'])for r in g),collections.Counter()))
 print('溢出/改派/定向/回退',*(sum(r['info'][k]for r in t)for k in ('lower','reroute','flips','fallback')))
 print('额外乘积',*[sum(r['extra'][k]for r in s)for k in range(2)])
 print('核内毫秒',*[round(statistics.median(r['median'][k]for r in s)*1000,4)for k in range(2)])
 print('原生重放最少、中位和最多',min(r['distinct']for r in d),statistics.median(r['distinct']for r in d),max(r['distinct']for r in d))
if __name__=='__main__':run()