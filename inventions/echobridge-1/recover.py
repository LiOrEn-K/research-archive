"""EchoBridge • examine bytes, never mount a disk, execute or extract a member."""
from pathlib import Path
import bisect, bz2, hashlib, io, json, re, struct, subprocess, tempfile, zipfile, zlib
P=Path(__file__).resolve().parent
sha=lambda d:hashlib.sha256(d).hexdigest()
L=b'PK\x03\x04';D=b'PK\x01\x02';E=b'PK\x05\x06'
def require(ok,reason):
    if not ok: raise ValueError(reason)
def unpack(fmt,d,p):
    return struct.unpack_from('<'+fmt,d,p)
def read_image(path):
    require(path.stat().st_size<=100_000_000,'image over limit')
    if path.name.endswith(('.bz2','.bz2.bin')):
        with bz2.open(path,'rb') as f: d=f.read(100_000_001)
    else: d=path.read_bytes()
    require(len(d)<=100_000_000,'image expands over limit')
    return d
def invoke(data,exe,*args):
    with tempfile.TemporaryDirectory(prefix='seams-') as folder:
        (Path(folder)/'sample.raw').write_bytes(data)
        x=subprocess.run([str(P/exe),'sample.raw',*map(str,args)],cwd=folder,capture_output=True,timeout=90)
        if x.returncode:raise ValueError(exe+': '+x.stderr.decode(errors='replace'))
        return json.loads(x.stdout)
def validate(d,n,c):
    o=zlib.decompressobj(-15);v=o.decompress(d,n+1)
    require(o.eof and not o.unused_data and not o.unconsumed_tail and len(v)==n and zlib.crc32(v)==c,'invalid stream')
def fix(raw,n,c,g,phase):
    require(0<g<len(raw) and g%512==0 and n<=5000000 and len(raw)<=24000000 and len(raw)-g<=2000000,'unsupported gap')
    params=[n,'%08x'%c,g,512,phase]
    one=invoke(raw,'checkpoint.exe',*params)
    info=dict(gap=g,phase=phase,size=n,crc=params[1],one=one)
    options=[raw[:a]+raw[a+g:] for a in one['hits']]
    if not options and g>=1024:
        two=info['two']=invoke(raw,'duo.exe',*params)
        if not two['hits'] and two['scope']=='pivot_only' and not raw[0]&6:
            from sameblock import solve
            two=info['diagonal']=solve(raw,n,c,g,512,phase)
        for a,x,b in two['hits']:
            options.append(raw[:a]+raw[a+x:b+x]+raw[b+g:])
    require(options and len(set(options))==1,'no unique byte string in searched class')
    r=options[0];validate(r,n,c)
    info['raw_sha256']=sha(r)
    return r,info
def local_index(d):
    indexes={}
    for m in re.finditer(re.escape(L),d):
        p=m.start()
        if p+30>len(d):continue
        fn,extra=unpack('HH',d,p+26)
        if 0<fn<=2048 and p+30+fn+extra<=len(d):
            key=(d[p+4:p+28],d[p+30:p+30+fn])
            indexes.setdefault(key,[]).append(p)
        require(len(indexes)<50000,'too many signatures')
    return indexes
def reconstruct(d,e,index,info):
    disk,cdisk,nb,n,length,offset,comment=unpack('HHHHIIH',d,e+4)
    require(disk==cdisk==0 and nb==n and 0<n<=2000 and e+22+comment<=len(d),'directory footer')
    q=base=e-length;require(base>=offset>0 and offset+length<=60000000,'directory offset')
    rows=[];total=0
    for _ in range(n):
        require(d[q:q+4]==D,'directory fragmented')
        fn,extra,desc=unpack('HHH',d,q+28)
        flags,method=unpack('HH',d,q+8)
        crc,packed,size=unpack('III',d,q+16)
        z,=unpack('I',d,q+42)
        total+=size
        require(0<fn<=2048 and not flags&9 and method in (0,8) and total<=60000000 and size<=5000000,'unsupported member')
        key=d[q+6:q+30],d[q+46:q+46+fn]
        rows.append((z,key,crc,packed,size,method))
        q+=46+fn+extra+desc
    require(q==e,'directory length')
    rows.sort()
    require(rows[0][0]==0,'nonzero first offset')
    pieces=[d[base:e+22+comment]]
    boundary=base;logical=offset
    for z,key,crc,packed,size,method in rows[::-1]:
        jump=logical-z
        opts=index.get(key,[])
        ix=bisect.bisect_right(opts,boundary-jump)-1
        require(ix>=0 and jump>0,'no order-preserving header')
        p=opts[ix];fn,ex=unpack('HH',d,p+26)
        start=p+30+fn+ex;g=boundary-p-jump
        require(start+packed==p+jump and g>=0,'local span')
        raw=d[start:boundary]
        if g:
            require(method==8,'non-deflate gap')
            record=dict(start=start,stop=boundary,observed=len(raw))
            info['repairs'].append(record)
            raw,stats=fix(raw,size,crc,g,(-start)%512);record.update(stats)
        elif method==8:validate(raw,size,crc)
        else:require(len(raw)==size and zlib.crc32(raw)==crc,'stored member')
        pieces.append(d[p:start]+raw)
        logical=z;boundary=p
    archive=b''.join(reversed(pieces))
    with zipfile.ZipFile(io.BytesIO(archive)) as zf:
        require(len(zf.infolist())==n and zf.testzip() is None,'ZIP read-back')
    info.update(first=boundary,end=e+22+comment,members=n,file_size=len(archive),sha256=sha(archive))
    return archive
def reorder(d,e,index):
    # A secondary test for a contiguous sector range with swapped runs.
    # First and last physical sector determine a signed displacement.
    disk,cdisk,nb,n,length,offset,comment=unpack('HHHHIIH',d,e+4)
    base=e-length
    require(base>=0 and 0<n<=2000 and nb==n and not (disk or cdisk) and d[base:base+4]==D,'footer')
    size=offset+length+22+comment
    end=e+22+comment;R=(size+511)//512;T=(end+511)//512
    require(0<R<=3000 and end<=len(d) and (end-size)%512==0,'alignment')
    anchors=[];q=base;total=0
    for i in range(n):
        require(d[q:q+4]==D,'fragmented directory')
        fn,ex,ds=unpack('HHH',d,q+28);z,=unpack('I',d,q+42)
        flags,m=unpack('HH',d,q+8);N,=unpack('I',d,q+24)
        total+=N
        require(z<offset and not flags&9 and m in (0,8) and N<=5000000 and total<=60000000,'unsupported')
        key=d[q+6:q+30],d[q+46:q+46+fn]
        opts=index.get(key,[])
        require(opts,'missing anchor')
        anchors.append((z,opts));q+=46+fn+ex+ds
    anchors.sort()
    require(q==e and anchors[0][0]==0,'start')
    def layouts(F):
        t=F+R-T
        if 0<t<R:
            for a in range(1,R-t):
                yield 'ACB',[(F,a),(T,t),(F+a,R-a-t)]
                yield 'BAC',[(F,a),(F-t,t),(F+a,R-a-t)]
        elif t==R:
            for a in range(1,R):
                yield 'BA',[(F,a),(F-R+a,R-a)]
        elif R<t<2*R:
            b=t-R
            for a in range(1,R-b):
                yield 'CBA',[(F,a),(T,b),(T-R+a+b,R-a-b)]
    def possible(runs):
        if any(p<0 or (p+n)*512>len(d) for p,n in runs):return False
        h=0;j=0
        for z,places in anchors:
            while z>=h+runs[j][1]*512:
                h+=runs[j][1]*512;j+=1
            if runs[j][0]*512+z-h not in places:return False
        return True
    found={};trials=0;readback=0
    for f in anchors[0][1]:
        if f%512:continue
        for tag,runs in layouts(f//512):
            trials+=1;require(trials<15000,'permutation limit')
            if not possible(runs):continue
            readback+=1;require(readback*size<=3500000000,'permutation budget')
            v=b''.join(d[p*512:(p+l)*512] for p,l in runs)[:size]
            if v[offset:]!=d[base:end]:continue
            try:
                with zipfile.ZipFile(io.BytesIO(v)) as zf:
                    if len(zf.infolist())!=n or zf.testzip() is not None:continue
                    ordered=sorted(zf.infolist(),key=lambda r:r.header_offset)
                    for r,nextpos in zip(ordered,[i.header_offset for i in ordered[1:]]+[offset]):
                        p=r.header_offset
                        a=p+30+sum(unpack('HH',v,p+26))
                        require(v[p:p+4]==L and a+r.compress_size==nextpos and unpack('III',v,p+14)==(r.CRC,r.compress_size,r.file_size),'local')
                        if r.compress_type==8:validate(v[a:nextpos],r.file_size,r.CRC)
                found[sha(v)]=(tag,runs,v)
                require(len(found)==1,'ambiguous')
            except (ValueError,RuntimeError,struct.error,zipfile.BadZipFile,EOFError,zlib.error,UnicodeError):continue
    require(len(found)==1,'no unique rotation')
    tag,runs,v=next(iter(found.values()))
    return dict(footer=e,repairs=[],method='rotation',order=tag,sector_runs=runs,members=n,file_size=len(v),sha256=sha(v),layouts=trials,readback=readback),v
def scan(d):
    index=local_index(d);results=[]
    for m in re.finditer(re.escape(E),d):
        require(len(results)<128,'too many directories')
        rec=dict(footer=m.start(),repairs=[])
        try:
            candidate=reconstruct(d,m.start(),index,rec)
        except (ValueError,RuntimeError,struct.error,zipfile.BadZipFile,EOFError,zlib.error,subprocess.TimeoutExpired,UnicodeError) as ex:
            rec['error']=str(ex);candidate=None
            try: rec,candidate=reorder(d,m.start(),index)
            except (ValueError,IndexError,struct.error) as other:rec['rotation_error']=str(other)
        results.append((rec,candidate))
    return results
if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser(description='EchoBridge: 512-byte aligned image; forward gaps or adjacent sector permutations. Read-only unless --sha256 is provided.')
    ap.add_argument('input',type=Path)
    ap.add_argument('--sha256',help='trusted SHA256 of original ZIP; save matching copy only')
    dest=ap.parse_args()
    found=scan(read_image(dest.input))
    print(json.dumps([v for v,_ in found],indent=2))
    if dest.sha256:
        ok=next((b for r,b in found if b is not None and sha(b)==dest.sha256.lower()),None)
        if ok is None:raise SystemExit('No matching archive. Nothing written.')
        target=Path('recovered-'+sha(ok)[:16]+'.zip')
        if target.exists():require(sha(target.read_bytes())==sha(ok),'different file exists')
        else:
            with target.open('xb') as f:f.write(ok)
        print(target.resolve())