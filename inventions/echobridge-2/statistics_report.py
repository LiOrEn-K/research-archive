from pathlib import Path
import json,statistics as st,collections
P=Path(__file__).resolve().parent
read=lambda n:json.loads((P/n).read_text(encoding='utf8'))
for v in ('study','reserved','total'):
 d=read(v+'.json') if v!='total' else read('study.json')+read('reserved.json')
 print(v,len(d),'exact',sum(r['exact'] for r in d),'old_scan',sum(r['old_scan'] for r in d),'categories',collections.Counter(r['category'] for r in d),'scan median',st.median(r['ms'] for r in d))
 print('paths',collections.Counter(j.get('path') for r in d for a in r['results'] for j in a['repairs']))
 for g in ('512','2048'):
  a=[r['controls'][g] for r in d if 'controls' in r]
  print(g,'n=',len(a),{key:sum(bool(r[key].get('exact')) for r in a) for key in ['system','old','new','joined','baseline']},'timeouts',sum(r['baseline']['aborted'] for r in a))
  m=[r for r in a if r['new'].get('exact')]
  print('same',g,len(m),'time',{k:round(st.median(r[k]['ms'] for r in m),2) for k in ('new','merged','nomerge','nocache')},'faster',sum(r['merged']['ms']<r['nomerge']['ms'] for r in m),sum(r['merged']['ms']<r['nocache']['ms'] for r in m))
  print('queries',sum(r['nomerge']['queries'] for r in m),sum(r['merged']['queries'] for r in m),'ops',sum(r['nocache']['opcount'] for r in m),sum(r['merged']['opcount'] for r in m))