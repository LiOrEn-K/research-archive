"""File-system experiment. Writes only ordinary, temporary disk image files.
Requires pyfatfs==1.1.0 and setuptools<81. Never mounts or modifies a device."""
from recover import *
import argparse,urllib.request,sys,time
def source(f,entry,allow):
    if not f.exists() and allow:
        require(entry['url'].startswith(('https://files.pythonhosted.org/','https://cfreds-archive.nist.gov/')),'host')
        with urllib.request.urlopen(entry['url'],timeout=90) as u:d=u.read(18000000)
        require(sha(d)==entry['sha256'],'network digest')
        with f.open('xb') as out:out.write(d)
    d=f.read_bytes()
    require(sha(d)==entry['sha256'],'wrong file')
    return d
def trial(tmp,d,filler,params):
    from pyfatfs.PyFat import PyFat
    from pyfatfs.PyFatFS import PyFatFS
    with zipfile.ZipFile(io.BytesIO(d)) as z:
        member=max(z.infolist(),key=lambda e:e.compress_size)
        start=member.header_offset+30+sum(unpack('HH',d,member.header_offset+26))
        width=member.compress_size
    a,b,s,t=params
    p=start+width*a//100;q=start+width*b//100
    image=tmp/'media.dd';image.touch(exist_ok=False)
    fat=PyFat();fat.mkfs(str(image),PyFat.FAT_TYPE_FAT16,32<<20,volume_id=864432);fat.close()
    with PyFatFS(str(image)) as fs:
        fs.writebytes('R.ZIP',d[:p])
        fs.writebytes('F1.BIN',filler[:s])
        with fs.openbin('R.ZIP','a') as h:h.write(d[p:q])
        fs.writebytes('F2.BIN',filler[s:s+t])
        with fs.openbin('R.ZIP','a') as h:h.write(d[q:])
        require(fs.readbytes('R.ZIP')==d,'file-system write check')
        first=fs.fs.root_dir.get_entry('R.ZIP').get_cluster()
        chain=list(fs.fs.get_cluster_chain(first));cb=fs.fs.bytes_per_cluster
        jumps=[[j+1,chain[j],v] for j,v in enumerate(chain[1:]) if v!=chain[j]+1]
        require(len(jumps)==2,'not fragmented twice')
    medium=image.read_bytes()
    begin=time.perf_counter()
    candidates=scan(medium)
    ms=1000*(time.perf_counter()-begin)
    ok=[r for r,data in candidates if data==d]
    row=dict(schedule=params,member=member.filename,image_sha256=sha(medium),cluster=cb,jumps=jumps,ms=ms,exact=len(ok)==1,candidates=[r for r,v in candidates])
    if ok:
        for r in ok[0]['repairs']:
            if 'two' in r:
                raw=medium[r['start']:r['stop']]
                args=[r['size'],r['crc'],r['gap'],512,r['phase']]
                row['thirds']=invoke(raw,'thirds.exe',*args[:4],r['start']-ok[0]['first'],len(d)) if start<((len(d)+511)//512//3)*512 and width+start>2*((len(d)+511)//512//3)*512 else None
                # Equal thirds of this *member* need not be equal thirds of the whole file.
                row['member_thirds']=invoke(raw,'thirds.exe',*args[:4],(-r['phase'])%512,width+(-r['phase'])%512)
                if r['two']['scope']=='pivot_only':
                    row['unshared']=invoke(raw,'separated.exe',*args)
                    if r['two']['rectangles']:
                        row['direct']=invoke(raw,'duo.exe',*args,3)
                        require(row['direct']['hits']==r['two']['hits'],'rectangle mismatch')
                    require(row['unshared']['hits']==r['two']['hits'],'control mismatch')
    return row
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--sources',type=Path,default=Path('sources'))
    ap.add_argument('--download',action='store_true')
    ap.add_argument('--save',type=Path,default=Path('my_fat.json'))
    args=ap.parse_args()
    args.sources.mkdir(exist_ok=True,parents=True)
    protocol=json.loads((P/'fat_inputs.json').read_text(encoding='utf8'))
    collection={key:source(args.sources/key,item,args.download) for key,item in protocol['files'].items()}
    log=[]
    for key,d in collection.items():
        for params in protocol['schedule']:
            with tempfile.TemporaryDirectory() as folder:
                fill=collection['certifi-2025.6.15-py3-none-any.whl'] if key.startswith('arc7') else collection['arc7.zip.bin']
                fill=fill[4096:]*6
                result=trial(Path(folder),d,fill,params)
                log.append(dict(file=key,**result))
                print(key,params,result['exact'],round(result['ms']),flush=True)
    with args.save.open('x',encoding='utf8') as out:json.dump(log,out,indent=1)