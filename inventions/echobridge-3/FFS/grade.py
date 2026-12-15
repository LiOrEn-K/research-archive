"""Score only after output has been persisted; no source image is needed."""
import json, sys
from pathlib import Path
D=Path(__file__).resolve().parent
def score(v):
 read=lambda name:json.loads((D/f'{name}{v}.json').read_text(encoding='utf-8-sig'))
 gold=read('reference'); rr=read('sector'); intact=read('strong')
 assert gold['sha256']==rr['image_sha256']==intact['image_sha256']
 t={e['runs'][0][0]:e for e in gold['entries']}
 intact_map={r['start']:r for r in intact['results']}
 rows=[]; ok=base=exact=miss=0; wrong=[]
 for p,e in t.items():
  target=e['sha256'];raw=intact_map.get(p)
  y=bool(raw and raw['sha256']==target and raw['runs']==e['runs'])
  exact+=int(y)
  need=(e['size']+8191)//8192
  active=min(max(0,need-12),2048)
  tests=[r for r in rr['runs'] if r['start']==p and r['active']]
  assert sum(r['active'] for r in tests)==active
  assert all(r['offset']==e['indirect'][0][0]+r['sector']*512 for r in tests)
  correct=[r for r in tests if r.get('sha256')==target]
  extrap=[r for r in correct if r['edge_candidate']]
  wrong.extend((e['name'],r['sector']) for r in tests if r['status']=='ok' and r.get('sha256')!=target)
  ok+=len(correct);base+=len(extrap);miss+=len(tests)
  rows.append(dict(name=e['name'],start=p,original_exact=y,sectors=len(tests),edge=len(extrap),split_or_edge=len(correct),
   extra=[dict(index=r['sector'],offset=r['offset'],split=r['split'],tested=r['tested'],bridge_trials=r['bridge_trials']) for r in correct if not r['edge_candidate']],
   failed=[dict(index=r['sector'],reason=r['status']) for r in tests if r not in correct],
   seconds=round(sum(r['sec'] for r in tests),5)))
 outside=[r['start'] for r in intact['results'] if r['start'] not in t]
 return dict(original_exact=exact,files=len(t),attempted=len(rr['runs']),excluded_headers=outside,active_sector_trials=miss,
     edge_accepted_and_exact=base,split_or_edge_accepted_and_exact=ok,wrong_accepted=wrong,details=rows)
if __name__=='__main__':print(json.dumps(score(sys.argv[1]),indent=1))


