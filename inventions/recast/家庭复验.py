"""离线复验，无网络、无管理员权限、无原地写入。仅处理普通 gzip 文件副本。"""
import argparse, hashlib, json, os, re, sys, time, zlib
from pathlib import Path
from collections import Counter
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'程序'))
from closed import dual
from lens import solve
from graft import plain,contexts
from recast import fix
from suffix import candidates
def digest(b):
 return hashlib.sha256(b).hexdigest()
def readfile(path):
 file=Path(path)
 if not file.is_file() or not (20<=file.stat().st_size<=1048576):raise ValueError('选用不超过 1 MiB 的普通文件副本。')
 return file.read_bytes()
def cutout(target,where):
 if len(where)not in (1,2) or any(c<512 or c%512 or c+512+9>len(target) for c in where):
  raise ValueError('位置应为文件内 512 对齐的字节偏移，头尾必须完整。')
 if len(where)==2 and not 1024<=where[1]-where[0]<=4608:
  raise ValueError('双缺口按递增顺序输入，两起点相隔 1024 至 4608 字节。')
 return [target[:where[0]]]+([target[where[0]+512:where[1]]]if len(where)==2 else [])+[target[where[-1]+512:]]
def search(pieces,old):
 d=plain(old);b,a=pieces[0],pieces[-1]
 if len(pieces)==2:
  ctx=next(contexts(b,[len(b)]))[1]
  stats=Counter()
  for patch,note in solve(b,a,d,ctx,stats,True):
   yield b+patch+a,'单缺口切点反演',note
  for patch in fix(b,a,d,ctx):
   yield b+patch+a,'左锚对照',{}
  for patch,note in candidates(b,a,d,ctx):
   yield b+patch+a,'后缀对照',note
 else:
  stats=Counter()
  for (left,right),note in dual(b,pieces[1],a,d,stats):
   yield b+left+pieces[1]+right+a,'双缺口端点编码',note
def verify(proposals,expected):
 if not re.fullmatch(r'(?:[a-fA-F0-9]{32}|[a-fA-F0-9]{64})',expected):
  raise ValueError('需要原压缩件在损坏前的 MD5 或 SHA-256。')
 fn=hashlib.md5 if len(expected)==32 else hashlib.sha256
 answers={}
 for candidate,name,note in proposals:
  if fn(candidate).hexdigest()==expected.lower():
   plain(candidate)
   answers.setdefault(candidate,(name,note))
 if len(answers)==1:
  data,(name,note)=next(iter(answers.items()))
  return data,name,note
 return None,'无唯一匹配，未输出文件',{}
def show(name,note):
 print('  '+name)
 if 'op'in note:print('  缺口展开长度',note['n'],'字节；旧段比目标多',note['delta'],'字节；首个切点',note['op'][1])
 if 'orientation'in note:print('  两段展开长度',note['grid'][0],note['grid'][2],'字节；两段删长',note['drift'],'；回退',note['orientation']['fallback'])
def demo():
 folder=ROOT/'样本'
 for item in json.loads((folder/'cases.json').read_text('utf8')):
  start=time.perf_counter();key=item['case'];print(key,item['path'],item['offsets'],flush=True)
  a=readfile(folder/(key+'.damaged.gz'));b=readfile(folder/(key+'.previous.gz'))
  if digest(a)!=item['masked']or digest(b)!=item['donor']or any(a[i:i+512]!=bytes(512) for i in item['offsets']):raise ValueError('测试材料已变更')
  proposals=list(search(cutout(a,item['offsets']),b))
  data,name,note=verify(proposals,item['manifest']['md5'])
  show(name,note)
  if (data is not None)!=item['should_recover'] or (data is not None and digest(data)!=item['original']):raise ValueError('结果与封存原件不一致')
  if verify(proposals,'0'*64)[0] is not None:raise ValueError('错误摘要未被拒绝')
  print('  通过，耗时 %.2f 秒'%(time.perf_counter()-start),flush=True)
 print('复验结果：3 份与原件 SHA-256 一致，1 份按预期未恢复，错摘要全部拒绝。')
def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--test',action='store_true')
 parser.add_argument('--damaged');parser.add_argument('--old')
 parser.add_argument('--offsets',type=int,nargs='+');parser.add_argument('--hash')
 parser.add_argument('--out')
 a=parser.parse_args()
 if len(sys.argv)==1 or a.test:demo();return
 if not all([a.damaged,a.old,a.offsets,a.hash,a.out]):parser.error('需要 --damaged --old --offsets --hash --out')
 target=Path(a.out)
 if target.exists():raise FileExistsError('输出必须是新文件。')
 damaged=readfile(a.damaged);old=readfile(a.old)
 result,name,note=verify(search(cutout(damaged,a.offsets),old),a.hash)
 show(name,note)
 if result is None:raise SystemExit(2)
 with target.open('xb')as w:w.write(result)
 if target.read_bytes()!=result:raise IOError('输出复读失败')
 print(target.resolve(),digest(result))
if __name__=='__main__':
 try:main()
 except (ValueError,OSError,zlib.error,IndexError,EOFError)as exc:
  print('输入或结果检查未通过：',exc,file=sys.stderr);raise SystemExit(1)