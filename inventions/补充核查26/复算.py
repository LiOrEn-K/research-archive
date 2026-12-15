from pathlib import Path
import itertools,json,hashlib,zlib,collections
import os,sys
if not __debug__:raise SystemExit('请使用普通模式')
os.chdir(Path(__file__).resolve().parent.parent)
f=Path('补充核查26');a=json.loads((f/'实测.json').read_text('utf8'));b=json.loads((f/'短跳.json').read_text('utf8'))
h=lambda x:hashlib.sha256(x).hexdigest()
assert len(a)==len(b)==7
for g in a,b:print([sum(u[k]for u in g)for k in ['geometry','attempted','complete','crc','same','exact']])
for t,s in zip(a,b):
 assert len(t['hits'])==t['same']==t['exact']==1
 e=t['hits'][0];assert (s['hits']==t['hits'])==(e['gap']<=16384)
 img=next(itertools.chain(Path('.').glob('*/'+t['image']),Path('数据').glob('*/'+t['image'])))
 with img.open('rb')as fp:
  fp.seek(t['header']);d=fp.read(e['cut']);fp.seek(e['start']);d+=fp.read(t['last_unavailable']-e['start'])
  missing=fp.read(e['missing'])
 assert h(d+missing)==e['sha']
 z=zlib.decompressobj(31);v=z.decompress(d)
 assert not z.eof and h(v)==e['decoded']and len(v).to_bytes(4,'little')[-e['missing']:]==missing
 print(e['gap'],e['missing'],len(v))
print(len({u['hits'][0]['sha']for u in a}))