"""Join published inventories by full digests. Post-hoc labels only, never solver input."""
import sys,json,collections
from pathlib import Path
here=Path(__file__).resolve().parent
def need(x,s):
 if not x:raise ValueError(s)
def load(p):return json.loads(p.read_text('utf-8-sig'))
def ok3(t):
 r=t['runs'];return len(r)==3 and max(r[0][1],r[1][1])<=65536 and r[2][1]<=262144 and all(0<b-p-n<=524288 for (p,n),(b,m)in zip(r,r[1:]))
def collect(group):
 g=[]
 for p in group:
  o=load(p)
  for row in o['entries']:
   if len(row['runs'])<=1:continue
   g.append(dict(image=p.name,inode=row['inode'],runs=row['runs'],sha256=row['sha256'],output_sha256=row['output_sha256']))
 return g
def counts(a):
 return dict(files=len(a),compressed=len({r['sha256']for r in a}),decoded=len({r['output_sha256']for r in a}),
             gaps=sum(len(r['runs'])-1 for r in a),segments={str(k):v for k,v in sorted(collections.Counter(len(r['runs'])for r in a).items())})
def compare(base):
 group=[base/k for k in ['独立A/Fedora-11-x86_64-Live-KDE.inventory.json','独立A/karmic-server-uec-amd64.inventory.json','独立A/NetBSD-7.2-amd64.inventory.json','外部D/openSUSE-11.4-KDE-LiveCD-x86_64.inventory.json','外部D/openSUSE-12.2-KDE-LiveCD-x86_64.inventory.json','外部C/CentOS-6.1-x86_64-LiveCD.gzip-ref.json','外部C/Fedora-12-x86_64-Live.gzip-ref.json']]
 group+=sorted((base/'数据').glob('*/*inventory.json'))
 need(len(group)==13,'13 original inventory files required')
 earlier=collect(group);need(counts(earlier)['files']==418,'original cohort changed')
 files=sorted(here.glob('*.inventory.json'));new=collect(files)
 known=collections.defaultdict(list)
 for a in earlier:known[a['sha256']].append(a)
 for r in new:
  for q in known[r['sha256']]:need(q['output_sha256']==r['output_sha256'],'incompatible output label')
 report=dict(original=counts(earlier),addition=counts(new),combined=counts(earlier+new),
  overlapping_sha256=len({t['sha256'] for t in earlier}&{t['sha256']for t in new}),
  overlapping_output_sha256=len({t['output_sha256']for t in earlier}&{t['output_sha256']for t in new}),
  same_compressed_new_layout=[dict(added=r,old=known[r['sha256']])for r in new if known[r['sha256']]],
  eligible_triples=[dict(added=r,overlap_in_original=known[r['sha256']])for r in new if ok3(r)])
 print(json.dumps({k:v for k,v in report.items()if not isinstance(v,list)}))
 q=here/'cross_e.json';data=(json.dumps(report,indent=1,ensure_ascii=False)+'\n').encode('utf8')
 if q.exists():need(q.read_bytes()==data,'cross-table mismatch')
 else:
  t=q.with_suffix('.json.tmp');t.write_bytes(data);t.replace(q)
if __name__=='__main__':compare(Path(sys.argv[1])if len(sys.argv)>1 else here.parent)