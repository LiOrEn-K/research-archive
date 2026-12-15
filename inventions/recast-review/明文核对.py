"""独立复算成功点的明文来源；仅计分，读取完整原件，不调用修复器。"""
from pathlib import Path
import hashlib,gzip,json,zipfile,zlib
D=Path(__file__).resolve().parent
if not __debug__:raise RuntimeError('请关闭 -O')
total=fragment=zero=left=0
with zipfile.ZipFile(D/'试验材料.zip')as z:
 for name in ('D11','J22'):
  for r in map(json.loads,(D/(name+'.jsonl')).read_text('utf8').splitlines()):
   old=z.read(r['donor']);raw=z.read(r['sha'])
   assert hashlib.sha256(old).hexdigest()==r['donor']and hashlib.sha256(raw).hexdigest()==r['sha']
   source=gzip.decompress(old);target=gzip.decompress(raw)
   for x in r['items']:
    if not x['f1']:continue
    total+=1;h=x['f1'][0];i=h['src'];n=h['n'];delta=h['delta']
    start=len(zlib.decompressobj(31).decompress(raw[:x['c']]))
    part=target[start:start+n];src=source[i:i+n+delta]
    k,a,b,v=h['op'];mid=src[a+v:b+v]if k<0 else v.to_bytes(k,'little')
    assert part==src[:a]+mid+src[b+delta:]
    same=delta==0 and k==0
    match=part in source
    assert match!=h['unseen'] and (not same or match)
    zero+=same;fragment+=match
    if match and not same:
     assert source[i:i+n]==part
     print(name,r['path'],x['c'],'净长度差',delta,'左侧连续取值相同')
     left+=1
assert (total,zero,fragment,left)==(715,679,682,3)
print('成功位置',total,'原对齐等长无编辑',zero,'另有左侧连续片段',left,'整段可在旧版找到',fragment)