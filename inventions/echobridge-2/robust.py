"""Robustness: same 18 real releases, new filler from an unrelated project.
This is post-freeze regression, not new independent files."""
from replay import *
def main(src,log):
    cfg=json.loads((P/'filler.json').read_text('utf8'))
    f=src/cfg['file']
    if not f.is_file():
        from fetch import download
        b=download(cfg['url'])
        require(sha(b)==cfg['sha256'],'filler')
        with f.open('xb') as o:o.write(b)
    foreign=f.read_bytes()
    require(sha(foreign)==cfg['sha256'],'digest')
    rng=random.Random(8117)
    sources=json.loads((P/'sources.json').read_text('utf8'))
    index={e['project']:e for e in sources}
    layouts=json.loads((P/'protocol.json').read_text('utf8'))['schedules']
    data=[]
    for group in ['study','reserved']:
        for r in json.loads((P/(group+'.json')).read_text('utf8')):
            project=r['project'];layout=r['layout']
            spec=index[project];d=(src/spec['file']).read_bytes()
            require(sha(d)==spec['sha'],'source')
            item=dict(project=project,layout=layout,group=group,cat=r['category'])
            for alter in [False,True]:
                with tempfile.TemporaryDirectory() as tmp:
                    medium,z=make(d,layouts[layout],Path(tmp),foreign[1048576:2100000] if alter else None)
                require(z==r['chain'],'geometry drift')
                found=scan(medium)
                key='foreign' if alter else 'original'
                b=[v for rec,v in found if v is not None]
                item[key]=dict(exact=b==[d],methods=[p.get('path') for rec,v in found for p in rec.get('repairs',[])],failures=[rec['error'] for rec,v in found if v is None])
                if alter:
                    pre=legacy.scan(medium)
                    item[key]['legacy']=[v for k,v in pre if v is not None]==[d]
                    # erase all file system metadata before the first data cluster
                    raw=bytes(z['physical'])+medium[z['physical']:]
                    item[key]['no_bpb']=[v for k,v in scan(raw) if v is not None]==[d]
                if r['category']!='two_inside':continue
                start=r['anchor'];block=medium[start:start+z['width']+r['total']]
                if not alter:require(sha(block)==r['raw_sha'],'reproduction mismatch')
                if r['controls']['2048']['new']['exact']:
                    # Same input contract for both, but the old solver proves the
                    # whole grid; the new kernel searches only one Huffman payload.
                    args=[z['n'],z['c'],r['total'],z['cb'],(-z['logical'])%z['cb']]
                    trials=[]
                    for k in range(3 if not alter else 1):
                        order=['old','new'];rng.shuffle(order);rec={}
                        for method in order:
                            ex='duo.exe' if method=='old' else 'seam.exe'
                            resp=invoke(block,ex,*args,0 if method=='old' else 3)
                            out={sha(block[:a]+block[a+x:b+x]+block[b+r['total']:]) for a,x,b in resp['hits']}
                            rec[method]=dict(ms=resp['ms'],calls=resp['zlib'],exact=out=={sha(d[z['logical']:z['logical']+z['width']])})
                        trials.append(rec)
                    item[key]['paired']=trials
            data.append(item)
            print(project,layout,item['original']['exact'],item['foreign']['exact'],item['foreign']['no_bpb'],flush=True)
    with log.open('x',encoding='utf8') as f:json.dump(data,f,indent=1)
if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]))