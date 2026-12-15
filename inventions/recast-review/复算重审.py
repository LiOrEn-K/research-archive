"""从逐项封存记录重算口径；Python 3.10+ 标准库，不执行二进制程序。"""
import sys,json,statistics as st,hashlib,zipfile,gzip
from pathlib import Path
D=Path(__file__).resolve().parent
R=D.parents[1]
if not __debug__:raise ValueError('请关闭 -O')
def read(p):return json.loads(p.read_text('utf8'))
def lines(p):return [json.loads(s)for s in p.read_text('utf8').splitlines()]
def h(s):return hashlib.sha256(s).hexdigest()
def keyed(rows):
 d={(v['sha'],v['c']):v for v in rows}
 assert len(d)==len(rows)
 return d
def prior(t):return bool(t['left']or t['right']or t['old_copy_oracle']or t['clean'])
def extra(t):return bool(t['f1'])and not prior(t)
def times(name,allz):
 z=keyed(lines(D/(name+'_fair.jsonl')))
 assert z.keys()==allz.keys()
 branches=[];good=[];matched=[]
 for key,t in allz.items():
  x=z[key]
  assert bool(t['fast'])==any(b['exact']for b in x['branches'])
  assert all(len(v)==(6 if t['fast']else 3) and min(v)>0 for v in x['search'].values())
  if t['fast']:matched.append(x)
  for b in x['branches']:
   assert all(len(v)==(12 if b['exact']else 4) and min(v)>0 for v in b['ns'].values())
   branches.append(b)
   if b['exact']:
    assert any(a['cut']in b['hits']and a['q']==b['q']and a['l']==b['l']and a['remove']==b['delta']and a['n']==b['n']for a in t['fast'])
    good.append(b)
 for label,data,k in [('全部分支',branches,'ns'),('成功分支',good,'ns'),('全部位置',list(z.values()),'search'),('成功位置',matched,'search')]:
  v={m:[st.median(row[k][m])for row in data]for m in data[0][k]}
  print(label,len(data),'微秒', {m:round(st.median(t)/1000,3)for m,t in v.items()},'2快于1',sum(a<b for a,b in zip(v['2'],v['1'])),'2快于3',sum(a<b for a,b in zip(v['2'],v['3'])), '1/2配对中位数',round(st.median(a/b for a,b in zip(v['1'],v['2'])),5),'3/2配对中位数',round(st.median(a/b for a,b in zip(v['3'],v['2'])),5))
def main():
 prev={(r['path'],r['d']):r['pos']for r in read(R/'再铸/实测/冻结方案.json')['pairs']}
 held=lines(D/'固定后文.jsonl')
 with zipfile.ZipFile(D/'试验材料.zip')as f,zipfile.ZipFile(D/'边缘材料.zip')as f2:
  docs={r['sha']:r for z in (f,f2) for r in json.loads(z.read('cases.json'))}
  assert len(docs)==410
  for tag in ['D11','J22','J22_edge']:
   rows=lines(D/(tag+'.jsonl')); z=f2 if tag.endswith('edge')else f
   assert len(rows)==len(set(r['sha']for r in rows))==len(set(r['plain']for r in rows))
   allz={};priorpaths=set();old=set();real={}
   for r in rows:
    s=r['sha'];doc=docs[s];ref=z.read(s);donor=z.read(doc['old'])
    assert h(ref)==s and h(gzip.decompress(ref))==r['plain']and h(donor)==r['donor']and doc['path']==r['path']and hashlib.md5(ref).hexdigest()==doc['md5']
    cuts=sorted(sorted(range(512,len(ref)-520,512),key=lambda c:h((r['path']+'#'+str(c)).encode()))[:4])
    assert doc['cuts']==cuts==[t['c']for t in r['items']]and len(cuts)==4
    pair=r['path'],r['donor']
    if pair in prev:priorpaths.add(s)
    for t in r['items']:
     c=t['c'];key=s,c;allz[key]=t;real[key]=h(ref[c:c+512])
     if c in prev.get(pair,[]):old.add(key)
     assert bool(t['left']or t['right']or t['f1'])==t['home'] and (ref[c:c+512]in donor)==t['old_copy_oracle']
   print('\n',tag,len(rows),'文件',len(allz),'位置')
   fields=['home','f1','fast','left','right','clean','old_copy_oracle','raw_bad','wrong_accept']
   a={k:{i for i,t in allz.items()if t[k]}for k in fields}
   a['base']={i for i,t in allz.items()if prior(t)};a['union']=a['base']|a['f1'];ex=a['f1']-a['base']
   files=lambda g:{i[0]for i in g}
   print('位置数/至少命中一点的文件数', {k:(len(g),len(files(g)))for k,g in a.items()})
   print('反演独有/涉及文件/新增有命中的文件/对照独有',len(ex),len(files(ex)),len(files(a['union'])-files(a['base'])),len(a['base']-a['f1']))
   if tag=='J22_edge':continue
   fix={(r['sha'],v['c']):v for r in held if r['group']==tag for v in r['items']}
   assert fix.keys()==allz.keys()and all((v['f1'],v['fast'],v['home'],v['extra'])==(bool(allz[i]['f1']),bool(allz[i]['fast']),allz[i]['home'],i in ex)for i,v in fix.items())
   same={k for k,t in fix.items() if t['held']}
   print('固定后文命中/比F1多/比F1少/新增中仍命中',len(same),len(same-a['f1']),len(a['f1']-same),len(same&ex))
   left=set(ex)
   for path in ([D.parent/'简法/standard.jsonl',D.parent/'简法/ordinary.jsonl']if tag=='D11'else [D/'J22_rules.jsonl',D/'J22_enum.jsonl']):
    cases=keyed(lines(path));assert cases.keys()==ex
    for i,r in cases.items():assert real[i]==r['reference_sha256']and r['exact']==(r['predicted_sha256']==real[i])and r['old']==docs[i[0]]['old']
    ok={i for i,r in cases.items()if r['exact']};left-=ok
    print(path.name,'命中',len(ok),'尝试',sum(r['counts']['attempts']for r in cases.values()))
   print('两法尚余/再扣固定后文',len(left),len(left-same))
   if tag=='J22':
    print('旧供体路径/同偏移/新增同偏移/剩余同偏移',len(priorpaths),len(old),len(ex&old),len(left&old))
    print('不重合偏移/家庭命中/新增',len(allz)-len(old),len(a['home']-old),len(ex-old))
    print('供体路径不重合的文件/家庭命中/新增',len(rows)-len(priorpaths),sum(i[0]not in priorpaths for i in a['home']),sum(i[0]not in priorpaths for i in ex))
    if (D/'J22_post.jsonl').exists():
     post=keyed(lines(D/'J22_post.jsonl'));assert post.keys()==left
     for i,r in post.items():assert real[i]==r['reference_sha256']and r['exact']==(r['predicted_sha256']==real[i])
     print('事后扩展尝试/命中',sum(v['counts']['attempts']for v in post.values()),sum(v['exact']for v in post.values()))
   if '--basic'not in sys.argv:times(tag,allz)
 op=lines(D/'分段重跑.jsonl')
 assert op==lines(R/'再铸/实测/真实分段.jsonl')
 print('分段文件/左锚/F1',len(op),sum(t['left']for r in op for t in r['tests']),sum(t['F1']for r in op for t in r['tests']))
 for name in ('../简法/standard.jsonl','../简法/ordinary.jsonl','J22_rules.jsonl','J22_enum.jsonl','J22_post.jsonl'):
  charge=keyed([u for u in lines(D/'重编码开销.jsonl')if u['source']==name])
  ctrl=keyed([u for u in lines(D/name)if u['exact']])
  assert charge.keys()==ctrl.keys()and all(u['control_attempts']==ctrl[i]['counts']['attempts']for i,u in charge.items())
  print(name,'共同成功/对照重编码/F1重编码',len(charge),sum(u['control_attempts']for u in charge.values()),sum(u['f1_counts']['crc_pass']for u in charge.values()))
 print('校对完毕。原始记录复算不等于现场修复。')
if __name__=='__main__':main()