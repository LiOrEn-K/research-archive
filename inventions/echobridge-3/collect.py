import json,hashlib,ctypes,subprocess,os,sys,requests,re,zipfile,concurrent.futures as cf
from pathlib import Path
G=4096
groups={'dev':"django/5.2.1 pip/24.3.1 reportlab/4.3.1 sympy/1.13.3 sqlalchemy/2.0.41 plotly/5.24.1 networkx/3.4.2 matplotlib-inline/0.1.7 fonttools/4.57.0 babel/2.17.0 pycparser/2.22 sphinx/8.2.3 pysnmp/7.1.16 setuptools/78.1.1 rdflib/7.1.4 streamlit/1.45.1", 'hold':"bokeh/3.6.3 awscli/1.37.9 pipenv/2024.4.1 transformers/4.49.0 jupyterlab/4.3.5 dash/2.18.2 astropy-iers-data/0.2025.3.24.0.35.32 pylint/3.3.5 faker/37.0.2 black/25.1.0 nbclassic/1.2.0 langchain-community/0.3.21 robotframework/7.2.2 wfdb/4.3.0 moto/5.1.1 pypdf/4.3.1"}
def geometry(base):
 a,b=ctypes.c_ulong(),ctypes.c_ulong()
 assert ctypes.windll.kernel32.GetDiskFreeSpaceW(Path(base).resolve().anchor,ctypes.byref(a),ctypes.byref(b),None,None) and a.value*b.value==G
def ext(p):
 q=subprocess.run(['fsutil.exe','file','queryextents',str(p.resolve())],check=True,capture_output=True).stdout
 k=[int(j,16) for j in re.findall(b'0x[0-9a-fA-F]+',q)]
 assert k and len(k)%3==0
 runs=[k[i:i+3] for i in range(0,len(k),3)]
 t=0
 for a,b,c in runs:assert a==t and b>0 and 0<c<2**44;t+=b
 assert (t-1)*G<p.stat().st_size<=t*G
 return runs
def get(k,base):
 try:
  u='https://pypi.org/pypi/'+k+'/json'
  rs=requests.get(u,timeout=22);rs.raise_for_status()
  entries=sorted([x for x in rs.json()['urls'] if x['filename'].endswith('-none-any.whl') and not x['yanked'] and x['size']<=16_000_000],key=lambda x:x['filename'])
  r=entries[0];p=base/r['filename'];assert p.parent==base and r['url'].startswith('https://files.pythonhosted.org/')
  if not p.exists():
   with requests.get(r['url'],stream=True,timeout=36) as y:
    y.raise_for_status()
    with p.open('xb') as out:
     for b in y.iter_content(65536):
      out.write(b);assert out.tell()<=16_000_000
  sha=hashlib.sha256(p.read_bytes()).hexdigest()
  assert sha==r['digests']['sha256'] and p.stat().st_size==r['size']
  with zipfile.ZipFile(p) as z: count=len(z.infolist());cd=z.start_dir
  return dict(project=k,meta=u,url=r['url'],file=p.name,sha=sha,size=r['size'],members=count,cd=cd,runs=ext(p))
 except Exception as e: return dict(project=k,error=str(e)[:160])
if __name__=='__main__':
 group=sys.argv[1]
 base=Path(group);base.mkdir(exist_ok=True);geometry(base)
 with cf.ThreadPoolExecutor(5) as pool: rows=list(pool.map(lambda k:get(k,base),groups[group].split()))
 (base/'inventory.json').write_text(json.dumps(rows,indent=1),encoding='utf8')
 for r in rows:print(r['project'],r.get('size'),len(r.get('runs',[])),r.get('members'),r.get('error',''))
