"""附加敏感性：保持原索引不变，仅在两套内存中的独立提取器将下限从 6144 改为 6000。"""
from recheck import *
import types,zipfile
def module(s):
 p=R/'取样'/(s+'.py')
 code=p.read_text('utf8')
 assert code.count('6144<=n<=1048576')==1
 o=types.ModuleType('sensitivity_'+s);o.__file__=str(p)
 exec(compile(code.replace('6144<=n<=1048576','6000<=n<=1048576'),str(p),'exec'),o.__dict__)
 return o
def extra():
 A=module('sample');B=module('verify')
 A.images={'focal':'留出/focal.ext4','jamfull':'重审/jamfull.ext4'}
 old,om,os=A.inventory('focal');print(B.disk(os,old,om))
 new,nm,ns=A.inventory('jamfull');print(B.disk(ns,new,nm))
 old={x['path']:x for x in old};man={x['path']:x for x in nm}
 used=set();clear=set()
 for group in ('取样','留出','外检'):
  for x in read(R/group/'index.json'):used.add(x['sha256']);clear.add(x['output_sha256'])
 for f in (R.parent/'回声桥四期/外部D').glob('*.inventory.json'):
  for x in read(f)['entries']:used.add(x.get('sha256'));clear.add(x.get('output_sha256'))
 for a,b,m,po in tasks('jamfull'):
  used.add(a['sha256']);clear.add(a['output_sha256'])
 for x in new:
  y=old.get(x['path'])
  if not y or min(x['size'],y['size'])>=6144:continue
  if x['output_sha256']==y['output_sha256']or x['sha256']in used or x['output_sha256']in clear:continue
  must(x['md5_verified']and y['md5_verified'])
  used.add(x['sha256']);clear.add(x['output_sha256'])
  yield x,y,man[x['md5_path']],cuts(x,4)
if __name__=='__main__':
 ex=list(extra());print(len(ex))
 rec=[];records=[]
 with zipfile.ZipFile(D/'边缘材料.zip','x',compression=zipfile.ZIP_STORED)as f:
  for x,y,m,po in ex:
   with (R/x['image']).open('rb',buffering=0)as fp:md=verify_manifest(fp,x,m)
   for z in x,y:f.writestr(z['sha256'],extract(z))
   records.append(dict(group='S',sha=x['sha256'],old=y['sha256'],path=x['path'],md5=md,md5_file=m['path'],md5_row=x['md5_line'],cuts=po,new_size=x['size'],old_size=y['size']))
  f.writestr('cases.json',json.dumps(records,ensure_ascii=False).encode())
 with open(D/'J22_edge.jsonl','x',encoding='utf8')as f:
  for t in ex:
   row=audit(t);print(json.dumps(row,ensure_ascii=False),file=f,flush=True)
   for z in row['items']:
    if z['f1']and not(z['left']or z['right']or z['clean']or z['old_copy_oracle']):print('extra',row['path'],z['c'])
