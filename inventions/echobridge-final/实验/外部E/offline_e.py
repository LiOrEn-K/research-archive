"""Offline consistency checks, without access to raw disk contents.
The on-disk tests are inventory.py and check_e.py; this checks records only."""
import hashlib,json,sys,collections
from pathlib import Path
P=Path(__file__).resolve().parent
def need(v,label):
 if not v:raise ValueError(label)
def load(k):return json.loads((P/k).read_text('utf-8-sig'))
def main():
 ref=load('verification.json')
 tables={q['image']:q for q in ref['reports']}
 need(len(tables)==len(ref['reports'])==8,'version requires eight images')
 need({q.name[:-15]+'.img'for q in P.glob('*.inventory.json')}==set(tables),'unexpected inventories')
 need(len({q['image_sha256']for q in tables.values()})==8,'distinct image labels')
 packed=set();decoded=set();trials=0;heads=0;gaps=0;files=0;total=0;archives=0;fit=[]
 for image,exp in sorted(tables.items()):
  tag=image[:-4]
  src=load(tag+'.source.json')
  inv=load(tag+'.inventory.json')
  need(all(k in inv and inv[k]==v for k,v in src.items()),'source record')
  need(inv['image']==image and inv['image_sha256']==exp['image_sha256'],'volume')
  need(inv['fragment']==4096 and inv['partition']==0 and inv['fs']=='ext4','geometry')
  need(inv['candidates']==exp['headers'] and len(inv['entries'])==exp['fragmented'] and not inv['skipped'],'sample counts')
  local=set();inodes=set();hist=collections.Counter();possible=[]
  for t in inv['entries']:
   r=t['runs'];hist[str(len(r))]+=1
   need(t['format']=='gzip' and len(r)>=2 and sum(b for a,b in r)==t['size'],'archive')
   need(t['inode'] not in inodes and t['runs'][0][0]%4096==0,'inode')
   inodes.add(t['inode'])
   need(all(0<=a<a+b<=inv['size'] and a%4096==0 for a,b in r),'bounds')
   need(all(b%4096==0 for a,b in r[:-1]),'nonfinal length')
   jumps=[b-p-n for (p,n),(b,v)in zip(r,r[1:])]
   need(jumps==t['gaps']and all(jumps),'runs and gaps')
   if len(r)==3 and max(r[0][1],r[1][1])<=65536 and r[2][1]<=262144 and all(0<g<=524288 for g in jumps):
    possible.append(t['inode']);fit.append((image,t['inode']))
   for k in ('sha256','output_sha256'):need(len(bytes.fromhex(t[k]))==32,'digest format')
   local.add(t['sha256']);packed.add(t['sha256']);decoded.add(t['output_sha256'])
   files+=1;gaps+=len(r)-1
  need(possible==exp['eligible_inodes']and dict(hist)==exp['segments'],'segment counts')
  need(len(local)==exp['unique_sha256'] and exp['rejected_memory_faults']==2*len(inodes),'test totals')
  trials+=exp['rejected_memory_faults'];heads+=inv['candidates'];total+=inv['size'];archives+=inv['archive_bytes']
  print(image,inv['candidates'],len(inodes),dict(hist))
 need((heads,files,gaps,len(packed),len(decoded),len(fit),trials)==(13445,116,121,116,116,3,232),'E summary')
 need(ref['unique_compressed']==len(packed)and total==21633410048 and archives==4142261227,'disk totals')
 pairs=load('matched_e.json')
 need(len(pairs)==4 and all(len(x['others'])==2 for x in pairs),'matched controls')
 need(sorted((x['image'],x['inode'])for x in pairs if len(x['runs'])==3)==sorted(fit),'matched labels')
 cross=load('cross_e.json')
 need(sorted((x['added']['image'][:-15]+'.img',x['added']['inode'])for x in cross['eligible_triples'])==sorted(fit),'original comparison')
 need(cross['addition']['files']==files and cross['addition']['gaps']==gaps,'combined totals')
 print('Records consistent. 13445 headers, 116 fragmented, 121 gaps, 3 eligible triples; no disk reread.')
if __name__=='__main__':main()