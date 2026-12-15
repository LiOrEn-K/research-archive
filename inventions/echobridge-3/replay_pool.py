"""Rebuild the recorded public-file page pool; no volume reads and no code installation."""
import sys,json,tempfile,urllib.request,hashlib
from pathlib import Path
from pool import make
if __name__=='__main__':
 group=sys.argv[1];out=Path(sys.argv[2])
 if group not in ('dev','hold') or out.exists():raise ValueError('group or output')
 source=Path(__file__).parent/'sparse'/(group+'.json')
 rows=json.loads(source.read_text('utf8'))
 with tempfile.TemporaryDirectory() as folder:
  parent=Path(folder)
  for r in rows:
   if 'runs' not in r:continue
   p=parent/r['file'];assert p.parent==parent and r['url'].startswith('https://files.pythonhosted.org/') and r['size']<=16000000
   with urllib.request.urlopen(r['url'],timeout=50) as f:d=f.read(r['size']+1)
   if hashlib.sha256(d).hexdigest()!=r['sha']:raise ValueError('SHA-256')
   with p.open('xb') as f:f.write(d)
  (parent/'inventory.json').write_bytes(source.read_bytes())
  make(parent,out)