"""给健康的384点兼容机准备30张乱序对照图。输出文件，不调用设备。"""
import verify as v
import csv,random,subprocess,json,hashlib
from pathlib import Path
out=Path('打样');out.mkdir(exist_ok=True)
bad=[101,315];jobs=[v.item(f'AB{12345000+i:08d}CD',bad) for i in range(1000)]
allout=v.call(jobs);picks=[i for i,k in enumerate(allout) if k[0]][:10]
denied=[i for i,k in enumerate(allout) if not k[0]][:10]
items=[]
for i in picks:
 t=jobs[i]['text'];B=v.row(v.bbase(t));D=v.dots(B,bad);Y=allout[i][1]
 assert v.read(v.pic(B))==v.read(v.pic(Y))==(t,t) and v.read(v.pic(D))==('','')
 assert v.dots(Y,bad)==Y
 for n,r in [('A 健康原码',B),('B 原码强制缺列',D),('C 等宽码强制缺列',Y)]:
  items.append((t,n,r))
random.Random(20261211).shuffle(items)
def jobs_for(rows):
 proc=subprocess.run(['node','-e','const {zpl}=require("./engine.js");console.log(JSON.stringify(JSON.parse(require("fs").readFileSync(0,"utf8")).map(zpl)));'],input=json.dumps(rows).encode(),stdout=subprocess.PIPE,check=True)
 z=json.loads(proc.stdout);assert len(z)==len(rows)
 for cmd,r in zip(z,rows):
  assert cmd=='^XA^PW384^LL128^LH0,0^LS0^LT0^PON^FWN^LRN^FO0,24^GFA,3840,3840,48,'+format(int(r,2),'096X')*80+'^FS^XZ\r\n'
 return z
z=jobs_for([a[2] for a in items])
(out/'30张_仅健康机缺列对照.zpl').write_bytes(''.join(z).encode('ascii'))
with (out/'配对答案.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f);w.writerow(['输出次序','应读编号','条件','命令SHA256']);w.writerows([[j+1,t,n,hashlib.sha256(s.encode('ascii')).hexdigest()] for j,((t,n,r),s) in enumerate(zip(items,z))])
with (out/'现场记录.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f);w.writerow(['输出次序','机型及序号','固件','分辨率','介质批次','打印速度','浓度','读码器1实际读数','读码器2实际读数','检测仪等级','孔径及波长','位置及尺寸','备注']);w.writerows([[i+1]+['']*12 for i in range(30)])
(out/'拒印对照.txt').write_text('坏列 101,315；r=0；W=384；x=25；p=2。以下十个编号均须拒印。\n'+'\n'.join(jobs[i]['text'] for i in denied),encoding='utf8')
print('Checked',len(z),'test labels; no device I/O. Indices',picks,denied)
