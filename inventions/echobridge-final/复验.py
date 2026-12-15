"""Offline household verification. Windows x64. Does not access raw devices or extract archive content."""
import sys,time,zipfile,io,json,hashlib,platform,os,ctypes as ct
from pathlib import Path
P=Path(__file__).resolve().parent
E=P/'实验'
sys.dont_write_bytecode=True
sys.path[:0]=[str(E/'next'),str(E),str(E/'边界7')]
if not __debug__:raise SystemExit('请不要使用 -O 优化选项。')
if sys.platform!='win32' or ct.sizeof(ct.c_void_p)!=8:raise SystemExit('需要 Windows x64 及 64 位 Python。')
from carve import go
from compare4 import exact
from recheck51 import zero
import audit_two,batch14,bit16,project17,resume_cases,assay,tempfile
H=lambda b:hashlib.sha256(b).hexdigest()
def need(cond,label):
 if not cond:raise RuntimeError('核对不符：'+label)
def load(p):return json.loads(Path(p).read_text('utf-8-sig'))
def main():
 t=time.perf_counter()
 print('回声桥｜离线复验。只读取包内测试盘，不扫描电脑磁盘。',flush=True)
 print('1 / 4　检查 32,768 个位置、重叠回引和空块。',flush=True)
 with (E/'relic128.raw').open('rb')as f:need(hashlib.file_digest(f,'sha256').hexdigest()=='74fba201ea04e78f7397025392def39c58cc5bfe6911c3daa83c51b2cd7f7dc2','原盘片段')
 values=exact()
 need(values['naive']['alias']==128,'直接分字节的反例')
 for mode in ('skip','xor'):need(values[mode]==dict(unique=32768,alias=0,nonliteral=33026),mode)
 need(zero()==18,'空块')
 print('两套编号均通过。直接用高低字节时，有 128 处会把历史误当成常量。',flush=True)
 print('2 / 4　从 RELIC 的原始 128 MiB 区间重建 14 段 ZIP。先搜索，后读答案。',flush=True)
 scans=[];all_data=[]
 for mode in (3,4):
  store=[]
  res=go(E/'relic128.raw',seal=mode,emit=lambda r,b:store.append((r,b)),audit=True)
  info=max(res['graph'],key=lambda e:e['joins'])
  need(info['audit_ok']==info['joins']==958,'逐路径核算')
  scans.append(dict(scheme=mode,seconds=res['sec'],metrics=info));all_data.append(store)
  print('异或' if mode==3 else '跳过相等编号','：',info['joins'],'条候选均已重新解压。',flush=True)
 need(scans[0]['metrics']==scans[1]['metrics']and scans[0]['metrics']['checks']==scans[0]['metrics']['valid']==1,'两法路径和工作量')
 truth=load(E/'relic_truth.json')
 spans=truth['extents'];spans[-1][1]-=sum(n for p,n in spans)-truth['size']
 for records in all_data:
  ok=[data for r,data in records if [[p+1152*1048576,n]for p,n in r['runs']]==spans and H(data)==truth['sha256']]
  need(len(ok)==1 and len(spans)==14,'压缩文件哈希或物理位置')
  with zipfile.ZipFile(io.BytesIO(ok[0])) as z:need(len(z.infolist())==6 and z.testzip()is None,'ZIP 全部成员')
 print('14 处物理位置、6 个成员及归档摘要全部相符。',flush=True)
 print('3 / 4　对原盘的 75 组汇合点重新计算逐位一致性。',flush=True)
 ref={r['key']:r for r in load(E/'bit16.json')['rows'] if r['image']=='RELIC'}
 need(len(ref)==75,'历史汇合点总数')
 with tempfile.TemporaryDirectory()as name:
  folder=Path(name)
  seen=set()
  for e in assay.collect(folder):
   key=e['key'];meta=e['window'];d=(folder/(key+'.raw')).read_bytes()
   w=(folder/(key+'.w')).read_bytes()
   need(H(d+w)[:24]==key,'局部输入摘要')
   row=bit16.measure(d,w,meta,0)
   need(all(row[f]==ref[key][f]for f in ('sha256','fixed','varying','varying_bits','best_bits','best_bytes','k','n')),'逐位一致性')
   seen.add(key)
  need(seen==set(ref),'汇合点覆盖')
 print('五种方法在 75 组、822 条历史上给出相同的确定位和不确定位。',flush=True)
 print('4 / 4　用构造边界测试交叉检查新算法。此项不计入真实盘数量。',flush=True)
 tested=0;geometric=0
 for name,d,limits,step,_ in audit_two.manufactured():
  if name=='positive-capacity':continue
  standard,possibilities=audit_two.oracle(d,*limits)
  for method in (2,10,11,14):
   got=batch14.test(bytes(d),*limits,method,step)
   need(standard==sorted(audit_two.compact(q)for q in got['hits']),name)
  tested+=1;geometric+=possibilities
 need(tested==151,'边界数量')
 need(geometric==4361,'边界几何')
 branch=resume_cases.run()
 need(json.loads(json.dumps(branch))==load(E/'resume_cases.json'),'连续暂停、解禁和错误校验')
 need(len(bit16.fixtures())==36 and len(project17.fixtures())==32,'边界构造')
 print('通过',tested,'项基础边界及',geometric,'种物理组合。')
 print('另通过 10 项续跑、36 项位掩码及 32 项校验投影测试。')
 out=P/'本次复验';out.mkdir(exist_ok=True)
 result=out/('记录_'+time.strftime('%Y%m%d_%H%M%S')+'_'+str(os.getpid())+'.json')
 with result.open('x',encoding='utf-8')as f:json.dump(dict(python=sys.version.split()[0],elapsed=round(time.perf_counter()-t,3),address=values,empty=18,relic=scans,archive_sha256=truth['sha256'],fixtures=tested,geometric=geometric,branches=len(branch),bit_cases=36,crc_cases=32,real_consensus=len(ref),passed=True),f,indent=1)
 print('复验通过。结果文件：',result)
 print('这次运行只验证包内样本与边界，不代表已重新运行全部外部镜像。')
if __name__=='__main__':main()