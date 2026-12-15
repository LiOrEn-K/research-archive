import hashlib,json,sys,zipfile,subprocess,io,concurrent.futures as cf
from pathlib import Path
ROOT=Path(__file__).resolve().parent
protocol=json.loads((ROOT/'protocol.json').read_text('utf8'))
sha=lambda x:hashlib.sha256(x).hexdigest()
def download(url):
    if not url.startswith(('https://pypi.org/pypi/','https://files.pythonhosted.org/')):raise ValueError('source')
    return subprocess.run(['curl.exe','-fsSL','--retry','1','--max-time','35','--max-filesize','14000000',url],capture_output=True,check=True,timeout=82).stdout
def fetch(key,raw):
    try:
        url='https://pypi.org/pypi/'+key+'/json'
        js=json.loads(download(url))
        rows=sorted([e for e in js['urls'] if not e['yanked'] and e['filename'].endswith('-none-any.whl') and 'py3' in e['filename'] and e['size']<=12*1024**2],key=lambda i:i['filename'])
        if not rows:return dict(project=key,error='no matching universal wheel')
        row=rows[0];p=raw/row['filename']
        if p.parent!=raw:raise ValueError('path')
        d=p.read_bytes() if p.exists() else download(row['url'])
        if sha(d)!=row['digests']['sha256']:raise ValueError('digest')
        if not p.exists():
            with p.open('xb') as f:f.write(d)
        with zipfile.ZipFile(io.BytesIO(d)) as z:
            t=z.infolist()
            i=max([e for e in t if e.compress_type==8 and e.compress_size<=2000000 and e.file_size<=5000000],key=lambda e:e.compress_size)
        return dict(project=key,meta=url,file=p.name,url=row['url'],sha=sha(d),size=len(d),n=len(t),member=i.filename,C=i.compress_size,N=i.file_size)
    except Exception as e:return dict(project=key,error=str(e))
if __name__=='__main__':
    raw=Path(sys.argv[1]);raw.mkdir(exist_ok=True,parents=True)
    with cf.ThreadPoolExecutor(4) as x:
        items=list(x.map(lambda k:fetch(k,raw),sum(protocol['cohorts'].values(),[])))
    for i in items:print(i['project'],i.get('error',i.get('C')))
    with (raw/'sources.json').open('x',encoding='utf8') as f:json.dump(items,f,indent=1)