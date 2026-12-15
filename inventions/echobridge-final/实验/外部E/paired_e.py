"""Post-hoc pair check: four files under three unmodified allocation layouts.
Inputs are existing SHA-labeled extents; this script is not a recovery algorithm."""
from pathlib import Path
import hashlib,json,sys,zlib
root=Path(__file__).resolve().parent
def need(x,msg):
 if not x:raise ValueError(msg)
def load(base,tag):
 q=json.loads((base/(tag+'.inventory.json')).read_text('utf-8-sig'))
 d=base/(tag+'.img')
 need(d.name==q['image']and d.stat().st_size==q['size'],'disk size')
 return q,d
def reread(img,r):
 runs=r['runs']
 with img.open('rb')as f:
  def piece(p,n):
   f.seek(p);s=f.read(n);need(n==len(s),'short extent');return s
  packed=b''.join(piece(*v)for v in runs)
 need(len(packed)==r['size']and hashlib.sha256(packed).hexdigest()==r['sha256'],'packed digest')
 z=zlib.decompressobj(31)
 decoded=z.decompress(packed)
 need(z.eof and not z.unused_data and not z.unconsumed_tail,'gzip')
 need(len(decoded)==r['output_size']and hashlib.sha256(decoded).hexdigest()==r['output_sha256'],'unpacked digest')
 return packed,decoded
def run(droot):
 source,here=load(root,'Fedora-12-x86_64-Live-KDE')
 targets=[load(droot,'openSUSE-'+v+'-KDE-LiveCD-x86_64')for v in ('11.4','12.2')]
 report=[]
 for t in source['entries']:
  if len(t['runs'])<3:continue
  packed,decoded=reread(here,t)
  others=[]
  for inv,p in targets:
   matches=[a for a in inv['entries']if a['sha256']==t['sha256']]
   need(len(matches)==1,'one comparison per source')
   r=matches[0];ref,x=reread(p,r)
   need(ref==packed and x==decoded,'bytes differ')
   need(len(r['runs'])==2 and r['runs'][0][1]==49152 and r['gaps']==[4096],'control layout')
   others.append(dict(image=p.name,runs=r['runs'],inode=r['inode'],same_bytes=True,same_output=True))
  report.append(dict(file=t['name'],sha256=t['sha256'],output_sha256=t['output_sha256'],image=here.name,runs=t['runs'],inode=t['inode'],others=others))
 need(sorted(len(t['runs'])for t in report)==[3,3,3,4],'incomplete set')
 p=root/'matched_e.json';s=(json.dumps(report,indent=1)+'\n').encode()
 if p.exists():need(p.read_bytes()==s,'result mismatch')
 else:
  t=p.with_suffix('.new');t.write_bytes(s);t.replace(p)
 print('4 files, 8 pair comparisons; compressed and expanded bytes equal.')
if __name__=='__main__':run(Path(sys.argv[1])if len(sys.argv)>1 else root.parent/'外部D')