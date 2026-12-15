"""Windows/MinGW reproducibility helper. User-selected workspace; no implicit downloads."""
import argparse,hashlib,sys,shutil,subprocess,json,os,tempfile
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlparse
HERE=Path(__file__).resolve().parent
DATA=HERE.parent/'数据'
MAP={'C':'','D':'唱片','E':'终验','F':'标测'}
def sha(f):
    h=hashlib.sha256()
    with f.open('rb') as fp:
        while b:=fp.read(1024*1024):h.update(b)
    return h.hexdigest()
def required(test,key):
    if not test:raise ValueError(str(key))
def sources(root,part):
    for k in part:
        j=json.loads((DATA/MAP[k]/'sources.json').read_text('utf8'))
        if k=='F':
            yield root/'SQAM.zip',j['archive_url'],j['archive_sha256'],175545976
        else:
            for a in j['files']:
                fn=a['filename'];required(fn.startswith(k) and Path(fn).name==fn and ':' not in fn,'filename')
                yield root/k/fn,a['url'],a['sha256'],int(a['bytes'])
def fetch(root,part,get):
    files=list(sources(root,part))
    for f,url,expected,n in files:
        if not f.exists() and get:
            u=urlparse(url);required(u.scheme=='https' and u.hostname in ('archive.org','cdn.freesound.org','tile.loc.gov','qc.ebu.io'),'origin')
            f.parent.mkdir(exist_ok=True,parents=True)
            with tempfile.TemporaryDirectory(dir=f.parent) as tmp:
                t=Path(tmp)/'download'
                with urlopen(url,timeout=180) as r,t.open('xb') as fp:
                    while chunk:=r.read(1024*1024):
                        fp.write(chunk);required(fp.tell()<=n,'oversize')
                required(t.stat().st_size==n and sha(t)==expected,f)
                t.rename(f)
        required(f.stat().st_size==n and sha(f)==expected,f)
        print('OK',f.name,flush=True)
    print(len(files),'sources,',sum(n for *_,n in files),'bytes')
def build(path):
    path.mkdir(parents=True,exist_ok=False)
    for f in HERE.glob('*.cpp'):shutil.copyfile(f,path/f.name)
    for name in ('oracle','assign','rapid','cascade','dual','lazy','dualfast','bound'):
        link=['-shared'] if name!='bound' else []
        out=name+('.dll' if link else '.exe')
        cmd=['g++','-std=c++17','-O3','-static','-save-temps=obj',*link,name+'.cpp','-o',out]
        subprocess.run(cmd,cwd=path,check=True)
        print(out,sha(path/out),flush=True)
    subprocess.run([str(path/'bound.exe'),'16','6'],check=True,cwd=path)
def call(name,*args):
    subprocess.run([sys.executable,'-B','-X','utf8',str(HERE/(name+'.py')),*map(str,args)],check=True)
def repeat(root,num):
    lib=root/'build';o=lib/'oracle.dll';d=lib/'dual.dll';s=lib/'cascade.dll'
    out=root/'run'
    required(all((lib/(a+'.dll')).exists() for a in ('oracle','cascade','dual','dualfast')),'run build first')
    fetch(root,'CDEF',False)
    out.mkdir(exist_ok=False);folders=[root/k for k in 'CDE']
    call('campaign',o,s,*folders,out/'campaign.csv','--jobs',num)
    # dualtest independently verifies both older outputs against the originals.
    call('dualtest',o,d,*folders,out/'dual.csv','--jobs',num)
    call('holdout',root/'SQAM.zip',o,d,out/'标测','--jobs',num)
    for sub in ('','标测'):
        for file in ('campaign.csv','dual.csv','dual_files.csv'):
            p=out/sub/file
            required(sha(p)==sha(DATA/sub/file),p)
            print('byte match',p.name,sha(p))
    call('fasttest',o,d,lib/'dualfast.dll',*folders,root/'SQAM.zip',out/'fast.csv')
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('task',choices=['build','fetch','verify','repeat'])
    p.add_argument('root',type=Path)
    p.add_argument('--part',choices=['C','D','E','F','CDE','CDEF'],default='CDEF')
    p.add_argument('--jobs',type=int,choices=[1,2,3],default=2)
    opt=p.parse_args();root=opt.root.resolve()
    if opt.task=='build':build(root/'build')
    elif opt.task=='repeat':repeat(root,opt.jobs)
    else:fetch(root,opt.part,opt.task=='fetch')
