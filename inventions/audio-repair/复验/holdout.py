"""EBU SQAM official archive, tracks 08--70. Tests only. No original recording redistributed.
python holdout.py SQAM.zip engine.dll dual.dll directory --jobs 3
"""
from dualtest import work
from campaign import digest,selections,process,COORD,Engine
from cascade import Cascade
from study import write
import census as c
import argparse,zipfile,json
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from tempfile import TemporaryDirectory
from hashlib import sha256
ID='7d6fcd0fc42354637291792534b61bf129612f221f8efef97b62e8942a8686aa'
def run(job):
    num,archive,library,dll=job
    name='%02d.flac'%num
    with zipfile.ZipFile(archive) as z, TemporaryDirectory() as d:
        title=z.read('EBU SQAM.m3u').decode('latin1').replace('\r','').split('\n'+name)[0].splitlines()[-1]
        path=Path(d)/('F'+name);raw=z.read(name);path.write_bytes(raw)
        x,y,sz,clips=c.decode(path)
        counts,windows,tot,span=selections(x,y)
        coord=digest(b''.join(COORD.pack(a,b) for a,b in windows))
        row=dict(file=path.stem,track=num,original_sha=sha256(raw).hexdigest(),title=title,
             frames=len(x),ff_frames=sz,clips=clips,all_diff_frames=tot,**counts,
             src_sha=digest(x),ff_sha=digest(y),intervals_sha=coord)
        c.check(len(x)==288000,'not a complete 6s track')
        if not windows:return row,None,[],None
        ref=dict(intervals_sha=coord,events=len(windows))
        check=process(x,y,windows,Engine(library),Cascade(dll),dict(file=path.stem,intervals_sha=coord))
        # Repeat file decoding and run-length calculation, comparing all fixed & local outputs.
        events,files=work(((path,row,ref,library,dll),check))
        return row,check,events,files
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('archive','engine','dll','out'):p.add_argument(k,type=Path)
    p.add_argument('--jobs',type=int,default=3)
    args=p.parse_args()
    c.check(digest(args.archive.read_bytes())==ID,'source zip sha')
    dest=args.out;dest.mkdir(parents=True,exist_ok=False)
    jobs=[(n,args.archive,args.engine.resolve(),args.dll.resolve()) for n in range(8,71)]
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:r=list(pool.map(run,jobs))
    write(dest/'events.csv',[a for a,b,f,g in r])
    write(dest/'campaign.csv',[b for a,b,f,g in r if b])
    write(dest/'dual.csv',[k for a,b,f,g in r for k in f]);write(dest/'dual_files.csv',[g for a,b,f,g in r if g])
    src={'source':'EBU SQAM, TECH 3253','archive_url':'https://qc.ebu.io/testmaterials/523/1/download/',
        'source_url':'https://qc.ebu.io/testmaterials/523/','archive_sha256':ID,
        'tracks':[8,70],'usage':'R&D test only; recordings not included. See EBU terms.'}
    (dest/'sources.json').write_text(json.dumps(src,indent=2),'utf8')
    print('tracks',len(r),'with_events',sum(bool(f) for a,b,f,g in r),'events',sum(len(f) for a,b,f,g in r))
