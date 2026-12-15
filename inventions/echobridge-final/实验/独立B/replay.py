"""Replay in a new result/ directory using only pinned public source inputs.
Search and truth checking run as independent processes. Execute without python -O.
"""
from pathlib import Path
import json,sys,shutil,subprocess,os,hashlib
root=Path(__file__).resolve().parent
working=root/'result'
def read(path):return json.loads(path.read_text('utf8'))
def stable(x):
 if isinstance(x,dict):return {k:stable(v)for k,v in x.items() if not k.endswith('seconds')}
 if isinstance(x,list):return [stable(v)for v in x]
 return x
def call(name,out=None):
 cmd=[sys.executable,'-B',name+'.py']
 if name=='blind':cmd+=['seed.dat']
 if out:
  temp=working/(out+'.pending')
  with temp.open('wb')as fp:
   subprocess.run(cmd,cwd=working,check=True,stdout=fp)
  temp.replace(working/(out+'.json'))
 else:subprocess.run(cmd,cwd=working,check=True)
def main():
 if not __debug__ or os.environ.get('PYTHONOPTIMIZE'):raise SystemExit('Assertions must be enabled')
 working.mkdir(exist_ok=True)
 for f in ['seed_windows','seed_check','dom','blind','seed_audit']:
  src=root/(f+'.py');dst=working/src.name
  if dst.exists()and dst.read_bytes()!=src.read_bytes():raise SystemExit('Existing result directory uses a different script')
  if not dst.exists():shutil.copyfile(src,dst)
 call('seed_windows')
 call('seed_check')
 call('dom')
 call('blind','seed_blind')
 call('seed_audit','seed_audit')
 for ident in ['seed_check','dom_check','seed_blind','seed_audit']:
  name=ident+'.json'
  left=read(working/name);right=read(root/'reference'/name)
  if stable(left)!=stable(right):raise RuntimeError('Result mismatch: '+name)
  print('MATCH',name)
if __name__=='__main__':main()
