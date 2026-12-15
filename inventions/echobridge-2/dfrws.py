from recover import *
import sys
def obtain(root,key,spec,url):
    p=root/key
    if not p.exists():
        require('--download' in sys.argv,'missing file; supply local files or --download')
        require(url.startswith('https://www.dropbox.com/s/'),'host')
        r=subprocess.run(['curl.exe','-fsSL','--max-filesize','50000000','--max-time','120',url],capture_output=True,check=True,timeout=130)
        require(sha(r.stdout)==spec['sha256'],'public archive changed')
        with p.open('xb') as f:f.write(r.stdout)
    require(sha(p.read_bytes())==spec['sha256'],'invalid archive')
    return p
if __name__=='__main__':
    import legacy
    folder=Path(sys.argv[1]);folder.mkdir(exist_ok=True,parents=True)
    spec=json.loads((P/'dfrws_sources.json').read_text(encoding='utf8'))
    with zipfile.ZipFile(obtain(folder,'dfrws06test.bin',spec['dfrws06test.bin'],spec['test_url'])) as z:d=z.read('dfrws-2006-challenge.raw')
    require(sha(d)==spec['dfrws.raw']['sha256'],'bad image')
    r=scan(d);old=legacy.scan(d)
    # Ground truth opened AFTER predicting all archives.
    with zipfile.ZipFile(obtain(folder,'dfrws06answers.bin',spec['dfrws06answers.bin'],spec['answers_url'])) as z:
        refs={k:z.read('fullfiles/'+k+'.zip') for k in ('4a','4b','4c')}
    result=[]
    for k,v in refs.items():
        best=[a for a,b in r if b==v]
        require(len(best)==1,'DFRWS '+k)
        result.append(dict(name=k,old=sum(b==v for a,b in old),matched=True,observation=best[0]))
        print(k,len(v),'exact',len(best),'descriptors',best[0].get('descriptors'))
    require(len(r)==3,'unexpected additional candidate')
    with Path(sys.argv[2]).open('x',encoding='utf8') as f:json.dump(result,f,indent=1)