"""从工作盘制作可随包离线复跑的受控实验材料，非修复器输入接口。"""
from recheck import *
import zipfile
with zipfile.ZipFile(D/'试验材料.zip','x',compression=zipfile.ZIP_STORED)as ar:
 have=set();records=[]
 for label,tag in [('D11','fresh'),('J22','jamfull')]:
  for x,y,m,po in tasks(tag):
   with (R/x['image']).open('rb',buffering=0)as f:md=verify_manifest(f,x,m)
   for z in (x,y):
    if z['sha256']not in have:
     a=extract(z);must(hd(a)==z['sha256']and hd(plain(a))==z['output_sha256'])
     ar.writestr(z['sha256'],a);have.add(z['sha256'])
   records.append(dict(group=label,sha=x['sha256'],old=y['sha256'],path=x['path'],md5=md,md5_file=m['path'],md5_row=x['md5_line'],cuts=po))
 ar.writestr('cases.json',json.dumps(records,ensure_ascii=False).encode())
print(len(records),len(have))