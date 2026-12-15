"""Conventional MFT-record carving by 1024-byte aligned FILE signatures.
Depends on parse functions in mft_a. No external reference, truth or file names supplied to scan.
"""
import json,mmap,re,time,sys,hashlib,collections,zipfile,zlib,struct
from pathlib import Path
from mft_a import u,need,get_data,validate
p=Path(__file__).resolve().parent
def scan(path):
 found=[];errors=[];seen=0
 with path.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as d:
  base=u(d,454,4)*512;limit=base+u(d,458,4)*512
  boot=d[base:base+512];need(boot[3:11]==b'NTFS    ' and u(boot,11)==512 and boot[64]==246 and limit<=len(d))
  cluster=512*boot[13]
  for m in re.finditer(b'FILE',d):
   s=m.start()
   if s%1024 or s<base or s+1024>limit:continue
   record=d[s:s+1024]
   if u(record,22)&2:continue
   try:row=get_data(record,s,base,cluster,limit)
   except ValueError:continue
   seen+=1
   first=row['extents'][0][0]
   if d[first:first+4]!=b'PK\x03\x04':continue
   data=b''.join(d[q:q+n] for q,n in row['extents'])[:row['size']]
   row['sha256']=hashlib.sha256(data).hexdigest()
   try:row['members']=validate(data)
   except (ValueError,zipfile.BadZipFile,EOFError,OSError,RuntimeError,zlib.error,UnicodeError,struct.error):errors.append(row);continue
   found.append(row)
 return dict(parsed=seen,archives=found,rejected=errors)
def run(folder,label):
 t=time.perf_counter()
 result=scan(folder/(label+'.vhd'))
 result['seconds']=time.perf_counter()-t
 r=json.loads((folder/'truth_a.json').read_text('utf8'))['archives']
 matched=[]
 for row in r:
  if row['intact']:
   matched.append(dict(file_id=row['file_id'],records=[a['record'] for a in result['archives'] if a['sha256']==row['sha256'] and a['extents']==row['extents']]))
 result['matched']=matched
 print(label,result['parsed'],len(result['archives']),len(matched),sum(bool(i['records']) for i in matched))
 print([i for i in matched if i['file_id'] in ['87092','74124','54632','89007','26283','68981']])
 z=folder/'raw_mft_a.tmp';z.write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf8');z.replace(folder/'raw_mft_a.json')
if __name__=='__main__':
 for label in sys.argv[1:] or ['ntfs-fragmented','ntfs-deleted','ntfs-quickformat']:
  run(p if label=='ntfs-fragmented' else p/label,label)
