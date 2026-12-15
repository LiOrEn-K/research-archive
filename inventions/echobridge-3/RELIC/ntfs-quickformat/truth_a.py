"""RELIC v1.0 CC0. Independent scoring only: extent concatenation is not recovery."""
import hashlib,mmap,os,io,json,zipfile,struct,sys,subprocess
from pathlib import Path
from collections import Counter
p=Path(__file__).resolve().parent
img=p/'ntfs-quickformat.vhd';table=p/'ntfs-quickformat.tsv'
repo="https://github.com/jlerouge/relic-dataset"
commit='cb7de624fb3c50f73e9a78e40111e3ca8a555a5c'
raw=f"https://raw.githubusercontent.com/jlerouge/relic-dataset/{commit}/"
arch='ntfs-quickformat.vhd.tar.zst'
META=dict(license="CC0",readme=f"{repo}/tree/{commit}",image=repo+'/releases/download/v1.0/'+arch,table=raw+'truth/'+table.name,sha256sums=raw+'SHA256SUMS',archive_sha256='e524590e4904900c5b1b68379a00000fd945cc84ed23b2178e49b5e11e0ef877',vhd_sha256='7b17873146bb5f4be39db8ad06cc630fd16ffc57c95830d6574b1f090d3f76a8',table_sha256='4302b63f628e528dffd2d873be8832e591b83381fd000c106779910a6e833b8d')
def sha(path):
 with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def check(ok):
 if not ok:raise ValueError('integrity failure')
def run():
 if not img.is_file():
  check(sha(p/arch)==META['archive_sha256'])
  subprocess.run(['tar','-xf',arch,img.name],cwd=p,check=True)
 check(sha(img)==META['vhd_sha256'] and sha(table)==META['table_sha256'])
 rows=[]
 with img.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as m:
  for line in table.read_text('utf-8-sig').splitlines():
   if line.startswith('#'):continue
   h,head,n,state,k,runs,name=line.split('\t')
   if not int(k):continue
   ext=[list(map(int,r.split('+'))) for r in runs.split(',')]
   check(len(ext)==int(k))
   first=ext[0][0];size=int(n)
   if not (name.lower().endswith(('.docx','.pptx','.xlsx','.zip','.odt','.odp','.ods','.epub','.jar','.xps')) or (m[first:first+4]==b'PK\x03\x04' and hashlib.sha256(m[first:first+min(size,4096)]).hexdigest()==head)):continue
   data=b''.join(m[o:o+l] for o,l in ext)[:size]
   actual=hashlib.sha256(data).hexdigest()
   row=dict(name=name,file_id=name.split('\\')[-1].split('_')[0],sha256=h,actual_sha256=actual,size=size,pieces=int(k),extents=ext,state=state,first_physical=first,increasing=all(b[0]>a[0] for a,b in zip(ext,ext[1:])),footer_present=b'PK\x05\x06' in data[-65557:],intact=actual==h,head_ok=hashlib.sha256(data[:4096]).hexdigest()==head)
   rows.append(row)
   if actual==h:
    ends=[];acc=0
    with zipfile.ZipFile(io.BytesIO(data)) as z:
     check(z.testzip() is None)
     row['members']=len(z.infolist())
     for o,l in ext[:-1]:
      acc+=l; entry=dict(end=acc)
      for i in z.infolist():
       a=i.header_offset+30+sum(struct.unpack_from('<HH',data,i.header_offset+26));b=a+i.compress_size
       if a<acc<b:
        entry.update(member=i.filename,method=i.compress_type,start=a,stop=b,size=i.file_size,crc='%08x'%i.CRC,cut=acc-a)
      ends.append(entry)
    row['cuts']=ends
   print(row['file_id'],k,state,row['intact'],row['head_ok'],row['footer_present'],row['increasing'],[i.get('method') for i in row.get('cuts',[])])
 result=dict(meta=META,archives=rows)
 tmp=p/'truth_a.tmp';tmp.write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf8');tmp.replace(p/'truth_a.json')
if __name__=='__main__':run()