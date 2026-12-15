"""独立检查样例中的浏览器导出、全部80行点阵以及逐路径结果。"""
import verify as v
from pathlib import Path
from PIL import Image
import json
dr=Path('样例')
t='AB12345678CD';bad=[101,315];base=v.bbase(t);br=v.row(base);D=v.dots(br,bad)
w,row,st,hx,why=v.call([v.item(t,bad)])[0]
assert st=='等宽改编'
v.pic(br).save(dr/'01_原码无故障.png')
v.pic(D).save(dr/'02_原码缺列模拟.png')
original=Image.open(dr/'03_等宽输出.png').convert('L')
assert original.size==(384,128) and original.tobytes()==v.pic(row).tobytes()
assert v.read(original)==(t,t) and v.read(v.pic(D))==('','')
data=(dr/'03_等宽输出.zpl').read_text('ascii').strip()
full='^XA^PW384^LL128^LH0,0^LS0^LT0^PON^FWN^LRN^FO0,24^GFA,3840,3840,48,'+format(int(row,2),'096X')*80+'^FS^XZ'
assert data==full
enum=v.enum(t)
rows=[dict(码字=a,校验=a[-2],第一列=int(v.row(a)[101]),第二列=int(v.row(a)[315])) for a in enum]
assert [list(o['码字']) for o in rows if not o['第一列'] and not o['第二列']]==[w]
sh={d:br[101-d]+br[315-d] for d in range(-2,3)}
assert not '00' in sh.values()
r=dict(编号=t,坏列=bad,基准码字=base,输出码字=w,输出读数=v.read(original),缺列原码读数=v.read(v.pic(D)),横移量与两列黑白值=sh,码流逐条=rows)
(dr/'04_逐路径计算.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf8')
print('PNG, ZPL and readers: OK. valid routes, candidates:',1,len(rows))
