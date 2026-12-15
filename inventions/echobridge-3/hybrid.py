"""Read-only comparison on RELIC NTFS images, no answer key supplied to either path."""
from pathlib import Path
import sys,json,hashlib
from carve import go
sys.path.insert(0,str(Path(__file__).resolve().parent/'RELIC'))
import mft_a
def join(src,method):
 result=go(src,method)
 key=lambda x:(x['sha'],tuple(map(tuple,x['runs'])))
 rec={key(x):dict(type='data',runs=x['runs'],sha=x['sha']) for x in result['found'] if 'sha' in x}
 m=mft_a.scan(src)['archives']
 for row in m:
  runs=row['extents'];runs[-1][1]-=sum(n for a,n in runs)-row['size']
  item=dict(sha=row['sha256'],runs=runs,record=row['record'])
  item['type']='both' if key(item) in rec else 'MFT'
  rec[key(item)]=item
 return dict(image=src.name,method=method,combined=list(rec.values()))
if __name__=='__main__':
 src=Path(sys.argv[1]);out=Path(sys.argv[2])
 if out.exists():raise FileExistsError(out)
 obj=join(src,sys.argv[3] if len(sys.argv)>3 else 'graph')
 with out.open('x',encoding='utf8') as f:json.dump(obj,f,indent=1)
 print(src.name,len(obj['combined']))
