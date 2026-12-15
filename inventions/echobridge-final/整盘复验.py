"""Read-only live-image test on the public KDE x86_64 distribution file.
Never mounts images. Does not read the physical grading list until the search ends."""
import hashlib,json,mmap,sys,time,os,subprocess,tempfile
from pathlib import Path
if not __debug__:raise SystemExit('请使用不带 -O 选项的 Python。')
sys.dont_write_bytecode=True
P=Path(__file__).resolve().parent
E=P/'实验'
sys.path[:0]=[str(E/'next'),str(E/'四段18')]
import seek,bidirect,batch14,four,matched
name='Fedora-12-x86_64-Live-KDE.img'
required='a2d97f633c0bbfc6e8821d882afae2671b6f3c4f8ee61d83c885558b5b538729'
def need(b,s):
 if not b:raise ValueError(s)
def say(*a):print(*a,flush=True)
def pack(p,h):
 if 'runs'in h:return h
 a=h['cut']
 if 'jump'in h:rr=[[p,a],[p+a+h['jump'],h['size']-a]]
 else:
  q=p+a+h['gap1'];r=q+h['mid']+h['gap2']
  rr=[[p,a],[q,h['mid']],[r,h['suffix']]]
 return dict(h,runs=rr)
def scan(img):
 start=time.monotonic()
 allrows={};steps=[]
 with img.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as d:
  need(seek.H(d)==required,'不是预定的原盘版本。')
  say('1 / 5　镜像校验通过。全盘扫描对齐的 gzip 头。')
  total,heads,ns=seek.heads(d)
  say('对齐头：',total,'连续读取失败：',len(heads))
  def accept(p,hits,kind):
   if hits:
    need(p not in allrows,'重复归类')
    allrows[p]=dict(method=kind,hits=[pack(p,x)for x in hits])
  def stage(kind):
   n=sum(1 for r in allrows.values()if r['method']==kind)
   steps.append([kind,n]);say(kind,'新增',n,'个头；尚未得到候选',len(heads)-len(allrows))
  left=65536;gap=4194304;span=262144
  for p in heads:
   x=seek.trial(d[p:p+left+gap+span],left,gap,span,3,512)
   accept(p,x['hits'],'近距离两段')
  stage('近距离两段')
  say('2 / 5　对剩余头尝试正向三段拼接。')
  for p in heads:
   if p in allrows:continue
   x=batch14.test(d[p:p+1441792],left,524288,left,524288,span,14)
   accept(p,x['hits'],'正向三段')
  stage('正向三段')
  say('3 / 5　重新扫描全盘的压缩块，尝试远距离或反向接尾。')
  with tempfile.TemporaryDirectory()as td:
   idx=Path(td)/'chain.hits';env=dict(os.environ,OMP_NUM_THREADS='3')
   with idx.open('xb')as w:subprocess.run([str(E/'chain.exe'),img.name],cwd=img.parent,stdout=w,env=env,check=True)
   tails,_=bidirect.index(d,idx)
  z=bidirect.run(d,[p for p in heads if p not in allrows],tails,1)
  for a in z['cases']:accept(a['pos'],a['hits'],'远尾两段')
  stage('远尾两段')
  say('4 / 5　对未命中的头尝试四段，并用普通解压器复核每个可达的前三段组合。')
  for p in heads:
   if p in allrows:continue
   tight=matched.Tight(batch14)
   x=four.search(tight,p,d[p:p+four.lens(16,64,span)],16,64,span)
   accept(p,x['hits'],'正向四段')
  stage('正向四段')
  took=time.monotonic()-start
  say('5 / 5　搜索结束。现在才读取文件系统清单，比较位置、长度和摘要。')
  ref=json.loads((E/'外部E'/name.replace('.img','.inventory.json')).read_text('utf-8-sig'))
  expected={e['runs'][0][0]:e for e in ref['entries']if len(e['runs'])>1}
  need(set(expected)==set(heads)==set(allrows),'未覆盖全部目标')
  for p,e in expected.items():
   hits=allrows[p]['hits']
   need(len(hits)==1 and all(e[t]==hits[0][t] for t in ('size','output_size','sha256','output_sha256','runs')),str(p))
   say('通过',e['name'],len(e['runs']),'段')
  need([v[1]for v in steps]==[13,3,3,1],'分步结果不符')
 return dict(sha256=required,heads=total,failures=len(heads),results=allrows,steps=steps,seconds=took,verified=True)
def main():
 paths=[P/name,E/'外部E'/name,P.parent/'外部E'/name]
 if len(sys.argv)>1:paths=[Path(sys.argv[1]).resolve()]
 img=next((x for x in paths if x.is_file() and x.name==name),None)
 if img is None:raise SystemExit('尚未找到 '+name+'。请将该文件放在脚本旁，或按家庭复验说明取得。')
 say('只读校验公开镜像文件。不会挂载分区，也不写入镜像。')
 r=scan(img);folder=P/'本次复验';folder.mkdir(exist_ok=True)
 out=folder/('整盘_'+time.strftime('%Y%m%d_%H%M%S')+'_'+str(os.getpid())+'.json')
 with out.open('x',encoding='utf-8')as f:json.dump(r,f,ensure_ascii=False,indent=1)
 say('20 个原始布局均在各自首次成功的搜索范围内唯一匹配。未搜索的范围仍可能有其他解。')
 say('用时（秒）：',round(r['seconds'],1),'  记录：',out)
if __name__=='__main__':main()