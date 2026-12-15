"""Prepare local masked cases from verified read-only partition extracts."""
from fresh import dataset
from multi import physical, verify_manifest
from bench import *
def create():
 store=P.parent/'样本'
 jobs=[('107B','/usr/share/doc/resolvconf/README.gz',[8704],True),('2cuts','/usr/share/doc/tar/changelog.Debian.gz',[9216],True),('2gaps','/usr/share/man/man8/tcpdump.8.gz',[13312,14336],True),('refusal','/usr/share/doc/chrony/FAQ.gz',[1024],False)]
 lookup={x['path']:(x,y,m)for x,y,m,po in dataset()}
 records=[]
 for title,path,cuts_,yes in jobs:
  x,y,m=lookup[path]
  d=extract(y)
  with (root/x['image']).open('rb',buffering=0)as w:
   md=verify_manifest(w,x,m)
   mask=bytearray();prev=0
   for c in cuts_:
    mask+=physical(w,x['runs'],prev,c);mask+=bytes(512);prev=c+512
   mask+=physical(w,x['runs'],prev,x['size'])
  assert hd(mask)!=x['sha256']
  for name,data in [('damaged',mask),('previous',d)]:
   out=store/(title+'.'+name+'.gz')
   if out.exists():assert out.read_bytes()==data
   else:
    with out.open('xb')as f:f.write(data)
  records.append(dict(case=title,offsets=cuts_,should_recover=yes,path=path,original=x['sha256'],donor=y['sha256'],masked=hd(mask),manifest={**m,'line':x['md5_line'],'md5':md},target_runs=x['runs'],old_runs=y['runs']))
 p=store/'cases.json'
 if p.exists():assert read(p)==records
 else:
  with p.open('x',encoding='utf8')as w:json.dump(records,w,ensure_ascii=False,indent=2)
if __name__=='__main__':create()