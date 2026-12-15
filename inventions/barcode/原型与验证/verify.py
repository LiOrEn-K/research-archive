# -*- coding:utf-8 -*-
"""独立验证：按连续区段分割而非余数位集求解，码表使用 python-barcode。
运行环境见使用说明。脚本不连接设备；验证对象是点阵及模拟失效后的光栅。"""
import csv,json,random,string,subprocess,time,sys,os
from pathlib import Path
from functools import lru_cache
from barcode.charsets.code128 import CODES,STOP
from PIL import Image, ImageFilter
import zxingcpp as zx
from pyzbar.pyzbar import decode,ZBarSymbol
from collections import Counter
import importlib.metadata as im
home=Path(__file__).resolve().parent
os.chdir(home)
dst=home/'验证记录';dst.mkdir(exist_ok=True)
T=tuple(CODES)+(STOP+"11",)
R=random.Random(20261211)
def row(w,x=25,p=2,W=384):
 s="".join(T[c] for c in w)
 return ("0"*x+''.join(c*p for c in s)).ljust(W,'0')
def wrap(a):return (*a,(a[0]+sum(i*c for i,c in enumerate(a[1:],1)))%103,106)
def bbase(t):return wrap([104]+[ord(v)-32 for v in t])
@lru_cache(maxsize=80)
def enum(t):
 # 将字符划分为非空的A/B段与C段。每个C段都消耗偶数个数字。
 n=len(t);res=[]
 def sub(i,prev,ws):
  if i==n:
   if len(ws)==1+n:res.append(wrap(ws))
   return
  if len(ws)>n:return
  for cs in ([1,0,2] if prev is None else [1,0] if prev==2 else [2]):
   w=ws+[103+cs if prev is None else 101-cs]
   step=2 if cs==2 else 1
   for k in range(i+step,n+1,step):
    u=t[k-step:k]
    if step==2 and not u.isdigit():break
    w.append(int(u) if step==2 else ord(u)-32)
    if len(w)>n+1:break
    sub(k,cs,w[:])
 sub(0,None,[])
 return res
def dots(r,pts):
 a=list(r)
 for i in pts:a[i]='0'
 return ''.join(a)
def pic(r):
 return Image.frombytes('L',(len(r),128),bytes([255])*len(r)*24+bytes(0 if x=='1' else 255 for x in r)*80+bytes([255])*len(r)*24)
def read(im):
 z=zx.read_barcode(im,formats=zx.BarcodeFormat.Code128,try_rotate=False,try_downscale=False,try_invert=False)
 ab=decode(im,symbols=[ZBarSymbol.CODE128])
 return (z.text if z else '',ab[0].data.decode('latin-1') if len(ab)==1 else '')
def typ(val,t):return 'ok' if val==t else 'none' if not val else 'wrong'
def check(out,params,mode,stats,data):
 w,y,status,hx,why=out;t=params['text'];b=params['bad'];p=params.get('p',2);W=params.get('W',384);x=params.get('x',25);r=params.get('r',0)
 protect=sorted({i for q in b for i in range(max(0,q-r),min(W,q+r+1))})
 baseline=row(bbase(t),x,p,W); C=11*p*(len(t)+1)+x
 clean=lambda z:all(z[i]=='0' for i in protect)
 base=clean(baseline)
 shift=any(clean(('0'*d+baseline)[:W] if d>=0 else (baseline[-d:]+'0'*(-d))) for d in range(-2,3))
 allw=enum(t); legal=[a for a in allw if clean(row(a,x,p,W))]
 assert bool(legal)==bool(w),(params,w,legal[:2])
 if w:
  assert tuple(w) in legal and y==row(w,x,p,W) and clean(y)
  assert len(y)==W and len(w)==len(t)+3
  assert hx==format(int(y,2),'0%dX'%(W//4))
  assert dots(y,b)==y
  assert y.find('1')==x and y.rfind('1')==x+(11*len(t)+35)*p-1
  assert status==('原码可用' if base else '等宽改编')
 else:assert status=='拒印'
 s=stats.setdefault(mode,Counter());s['n']+=1;s['B']+=base;s['shift']+=shift
 s['out']+=bool(w);s['rescue']+=bool(w) and not base;s['shift_miss']+=bool(w) and not shift;s['refused']+=not w
 s['shift_only']+=shift and not w
 before=read(pic(dots(baseline,b)));after=read(pic(dots(y,b))) if y else ('','')
 for k in range(2):
  s['B%d_'%k+typ(before[k],t)]+=1
  if w:s['Y%d_'%k+typ(after[k],t)]+=1
 if w:assert after==(t,t),(t,w,after)
 s['B_both']+=(before==(t,t));s['both_added']+=bool(w) and before!=(t,t);s['both_lost']+=not w and before==(t,t)
 data.append([mode,t,','.join(map(str,b)),r,int(base),int(shift),len(legal),status,' '.join(map(str,w or [])),*(typ(z,t) for z in before),*(typ(z,t) if y else '-' for z in after),why])
def call(ins):
 return json.loads(subprocess.run(['node','batch.js'],input=json.dumps(ins).encode(),stdout=subprocess.PIPE,check=True).stdout)
def item(t,b,r=0):return dict(text=t,bad=b,r=r)
def main():
 cases=[];labels=[]
 def add(m,*a):cases.append(item(*a));labels.append(m)
 for m in ('single','double','triple','pair','tolerance'):
  for k in range(1000):
   t=''.join(R.choices(string.ascii_uppercase,k=2)+R.choices(string.digits,k=8)+R.choices(string.ascii_uppercase,k=2))
   b=R.sample(range(25,359),dict(single=1,double=2,triple=3,pair=1,tolerance=2)[m])
   if m=='pair':b=[min(b[0],357),min(b[0],357)+1]
   add(m,t,sorted(b),int(m=='tolerance'))
 for i in range(384):add('sweep','AB12345678CD',[i])
 for t in ['ABCDEFGHIJKL','012345678901','12345A-67890','X1234567890Y']:
  for _ in range(40):add('cross',t,sorted(R.sample(range(25,359),2)))
 a=time.perf_counter();outs=call(cases);elapsed=time.perf_counter()-a
 assert len(outs)==len(cases)
 stats={};data=[]
 for j,(out,params,m) in enumerate(zip(outs,cases,labels)):
  check(out,params,m,stats,data)
  if j%1000==0:print('verified',j,flush=True)
 d=stats['double'];assert d['rescue']>=.25*(d['n']-d['B']) and d['shift_miss']>0
 with (dst/'逐例.csv').open('w',encoding='utf-8-sig',newline='') as f:
  c=csv.writer(f);c.writerow('组别 编号 坏列0基 保护半径 B零冲突 正负2点内可平移 合格路径数 结论 码字 原ZXing 原ZBar 新ZXing 新ZBar 原因'.split());c.writerows(data)
 result=dict(seed=20261211,N=len(cases),versions={m:im.version(m) for m in ['Pillow','python-barcode','pyzbar','zxing-cpp']},engine_sec=round(elapsed,3),statistics=stats)
 (dst/'汇总.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf8')
 print(json.dumps(result,ensure_ascii=False))
if __name__=='__main__':main()
