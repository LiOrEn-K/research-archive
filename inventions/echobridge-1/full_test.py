from recover import *
import argparse,time,urllib.request
def run(images,originals,download=False):
    references=json.loads((P/'catalog.json').read_text(encoding='utf8'))
    def obtain(root,key,rec):
        f=root/key
        if not f.exists() and download:
            root.mkdir(exist_ok=True,parents=True)
            require(rec['url'].startswith('https://cfreds-archive.nist.gov/FileCarving/'),'source')
            with urllib.request.urlopen(rec['url'],timeout=60) as u: v=u.read(14000000)
            require(sha(v)==rec['sha256'],'download digest')
            with f.open('xb') as out:out.write(v)
        require(sha(f.read_bytes())==rec['sha256'],key+' source digest')
        return f
    data={};found={}
    for name,rec in references['images'].items():
        src=obtain(images,name,rec)
        d=read_image(src);t=time.perf_counter();results=scan(d)
        data[name]=dict(sha256=rec['sha256'],bytes=len(d),ms=round((time.perf_counter()-t)*1000,3),candidates=[v for v,b in results])
        found[name]=results
    # Never use a clean file to identify a boundary or generate a candidate.
    refs={}
    for name,rec in references['originals'].items():
        refs[rec['sha256']]=(name,obtain(originals,name,rec))
    for name,rows in found.items():
        for v,b in rows:
            if b is None:continue
            target=refs.get(sha(b))
            require(target is not None and target[1].read_bytes()==b,'byte mismatch')
            v.update(original=target[0],byte_match=True)
        print(name,len(rows),sum(r.get('byte_match',False) for r,b in rows))
    return data
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--images',type=Path,default=Path('sources'))
    ap.add_argument('--originals',type=Path,default=Path('sources'))
    ap.add_argument('--download',action='store_true',help='fetch missing public NIST files')
    ap.add_argument('--output',type=Path,default=Path('my_scan.json'))
    opts=ap.parse_args()
    data=run(opts.images,opts.originals,opts.download)
    with opts.output.open('x',encoding='utf8') as f:json.dump(data,f,indent=1)
    rows=[r for v in data.values() for r in v['candidates']]
    require(len(rows)==27 and all(r.get('byte_match') for r in rows),'incomplete')
    print('PASS: byte-identical',len(rows),'distinct',len(set(i['sha256'] for i in rows)))