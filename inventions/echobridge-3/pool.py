import struct,json,sys,time,subprocess
from pathlib import Path
import pages as m
def make(folder,out,base=None,select=None):
 p=Path(folder);inventory=json.loads((p/'inventory.json').read_text('utf8'));blocks={}
 for r in inventory:
  if not 'runs' in r or (select and r['file'] not in select):continue
  d=(p/r['file']).read_bytes();assert m.H(d)==r['sha']
  for a,n,b in r['runs']:
   for j in range(n):
    x=b+j;assert x not in blocks;blocks[x]=d[(a+j)*4096:(a+j+1)*4096].ljust(4096,b'\0')
 k=sorted(blocks)
 with open(out,'wb') as f:
  f.write(b'ECHOPG03'+struct.pack('<I'+str(len(k))+'Q',len(k),*k))
  for x in k:f.write(blocks[x])
if __name__=='__main__':make(sys.argv[1],sys.argv[2])