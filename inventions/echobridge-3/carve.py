import sys,os,subprocess,time,json,hashlib,tempfile
from pathlib import Path
from pages import Pool,staged,H
from graph import Graph
ROOT=Path(__file__).resolve().parent
def go(src,method='graph',seal=3,verbose=False,emit=None,audit=False):
 t=time.perf_counter()
 src=Path(src).resolve()
 graph=None
 if method=='graph':
  if not src.name.isascii():raise ValueError('use an ASCII basename')
  output=subprocess.run([str(ROOT/'islands.exe'),src.name],cwd=src.parent,capture_output=True,check=True,timeout=180)
  hits=[tuple(map(int,line.split())) for line in output.stdout.splitlines()]
  graph=Graph(hits,seal=seal,audit=audit)
 t1=time.perf_counter()
 p=Pool(src)
 try:
  res=staged(p,method,graph,verbose)
  if emit:
   for r in res:
    for z in (r,r.get('alternative',{})):
     if not z.get('sha'):continue
     data=b''.join(p.read(x,n)for x,n in z['runs'])
     if H(data)!=z['sha']:raise ValueError('readback changed')
     emit(z,data)
 finally:p.close()
 return dict(image=src.name,method=method,mode=seal,sec=time.perf_counter()-t,anchor_sec=t1-t,found=res,graph=graph.history if graph else [])
if __name__=='__main__':
 import argparse
 a=argparse.ArgumentParser(description="Read a small raw image or Echo page pool; no extraction without a trusted SHA-256.")
 a.add_argument('image',type=Path);a.add_argument('output',type=Path)
 a.add_argument('--method',choices=['graph','split','direct','pool'],default='graph')
 a.add_argument('--mode',type=int,choices=[0,1,2,3],default=3)
 a.add_argument('--sha256');a.add_argument('--audit',action='store_true')
 opt=a.parse_args()
 if not opt.image.is_file() or opt.image.stat().st_size>2400000000:raise SystemExit('image size or path')
 if opt.output.exists():raise SystemExit('choose a new JSON name')
 exported=[]
 def save(r,data):
  if not opt.sha256 or H(data)!=opt.sha256.lower():return
  out=opt.output.with_name('recovered-'+H(data)+'.zip')
  if out.exists() and out.read_bytes()!=data:raise FileExistsError('output conflict')
  if out in exported:return
  if not out.exists():
   with out.open('xb') as f:f.write(data)
  exported.append(out);print(out)
 result=go(opt.image,opt.method,opt.mode,False,save if opt.sha256 else None,opt.audit)
 with opt.output.open('x',encoding='utf8') as f:json.dump(result,f,indent=1)
 print(opt.image.name,len([x for x in result['found']if 'sha' in x]),round(result['sec'],3),'s')
 if opt.sha256 and not exported:raise SystemExit('No matching candidate; no archive written.')