"""Windows x64 本机复验。自带音频保留原文件，不修改和上传录音。"""
from fold import *
import hashlib,math,shutil,subprocess
from datetime import datetime
import csv
def terms(s):
 return int(12*s[0]+7*(s[8]+s[12])+6*s[10])
def db(val):return '-inf' if val==0 else '%.4f'%(20*math.log10(val/(32768*8192)))
def run(f,file,write=False):
 p=Path(file).resolve(strict=True)
 if p.suffix.lower() not in ('.wav','.mp3','.ogg','.flac','.m4a','.aac','.opus','.aif','.aiff'):
  raise ValueError("请选择本机的 WAV / MP3 / FLAC / OGG 等音频文件。")
 print('\n'+p.name,flush=True)
 x=mono(p)
 if not 0<len(x)<=48000*600:raise ValueError('家庭版每段限 10 分钟，音频不能为空')
 modes=[42,47,51,52,53,54]
 y=truth(x,4800)
 print('时长 %.3f 秒，%s 个滑窗。'%(len(x)/48000,format(4*max(0,len(x)+11-4800)+1,',')))
 results={}
 for m in modes:
  a,s=rolling(f,x,m)
  if not np.array_equal(a,y):raise ArithmeticError('不一致：R'+str(m))
  results[m]=s
  print('R%d   精确预求和 %8d   滤波系数乘项 %10d   逐窗峰值及首位置一致'%(m,s[8],terms(s)))
 if terms(results[51])>terms(results[42]) or results[51][8]>results[53][8]:raise ArithmeticError('工作量断言不通过')
 print('先算全部 → 按需计算：少做 {:,} 次先导和，少用 {:,} 个滤波乘项。'.format(results[42][8]-results[51][8],terms(results[42])-terms(results[51])))
 idx=int(np.argmax(y[:,1]));v,t=map(int,y[idx,1:]);t=max(0,t)
 print('原采样最大绝对值 %d；示例滤波器的整轨最高值 %s dB，相对数字满刻度。'%(np.max(np.abs(x.astype(np.int32))),db(v)))
 print('最早最高点在 4 倍率输出序号 %d，约 %.6f 秒（未扣滤波延迟）。'%(t,t/192000))
 print('连续游程 {:,} 段，结果 SHA256 {}'.format(len(y),digest(y)))
 if write:
  target=D.parent/('首峰_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.csv')
  with target.open('x',encoding='utf-8-sig',newline='') as out:
   cw=csv.writer(out);cw.writerow(['第一窗起点_4倍序号','末窗起点_含','峰值整数','相对满刻度_dB','最早位置_4倍率_静音取各窗起点'])
   i=0
   for end,v,t in y:
    cw.writerow([i,end,v,db(int(v)),t if t>=0 else '各窗起点']);i=end+1
  print('首峰轨迹：',target)
def main():
 if sys.platform!='win32' or ct.sizeof(ct.c_void_p)!=8 or not ct.windll.kernel32.IsProcessorFeaturePresent(40):raise RuntimeError('需要支持 AVX2 的 Windows x64 和 64 位 Python。')
 if not shutil.which('ffmpeg'):raise RuntimeError('未找到 ffmpeg，请将其加入 PATH。')
 cfg=read(D/'S4.json')
 for name in ('fold.dll','fold.py','bench.py','driver.py'):
  if hashb((D/name).read_bytes())!=cfg['pins'][name]:raise ValueError('文件版本不匹配：'+name)
 f=loadflow()
 print('本机核对：48 kHz 单声道 PCM16 / 每移一格计算一个 100 ms 窗 / 整数精确比较')
 if len(sys.argv)>1:
  for path in sys.argv[1:]:run(f,path,True)
 else:
  for group in ['终测留出','音频留出']:
   for r in read(D/(group+'.json')):
    if group=='音频留出'and r['name']!='esc10_dog.wav':continue
    p=D.parent/group/r['name']
    if hashb(p.read_bytes())!=r['sha256']:raise RuntimeError('录音哈希不符')
    run(f,p)
 print('\n通过：以上文件各窗口的峰值与最早位置均与全卷积相同。乘项未计入筛选、队列和内存成本。')
if __name__=='__main__':main()