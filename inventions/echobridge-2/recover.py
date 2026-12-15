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
def fat_geometry(d):
    # Geometry is a hint. No FAT entries, file names or allocation chain.
    if len(d)<512 or d[510:512]!=b'\x55\xaa' or d[0] not in (0xe9,0xeb):return None
    b,s,r,f,e,small,media,z=unpack('HBHBHHBH',d,11)
    blocks=small or unpack('I',d,32)[0]
    if b!=512 or s<2 or s>64 or s&(s-1) or r<1 or f not in (1,2) or not e or not z:return None
    start=r+f*z+(32*e+511)//512
    count=(blocks-start)//s
    if not (4085<=count<65525 and blocks*b<=len(d) and 2*(count+2)<=b*z):return None
    return s*b,start*b
def grid_repair(raw,n,c,g,step,phase):
    params=[n,'%08x'%c,g,step,phase]
    info=dict(gap=g,phase=phase,size=n,crc=params[1],step=step)
    options=[]
    def add(v):
        if options:require(options[0]==v,'ambiguous byte strings')
        else:options.append(v)
    one=info['one']=invoke(raw,'checkpoint.exe',*params)
    for a in one['hits']:add(raw[:a]+raw[a+g:])
    if options:info['path']='one'
    if not options and g>=2*step:
        # A final compressed block cannot contain another pivot header.
        # Search a last-block seam first. Else use an inter-block pivot.
        order=['seam','joined'] if raw[0]&1 and raw[0]&6 else ['joined','seam']
        for mode in order+['fixed']:
            try:r=invoke(raw,mode+'.exe',*params,3 if mode=='seam' else 1)
            except ValueError as ex:
                info[mode]=dict(error=str(ex));continue
            info[mode]=r
            for a,x,b in r['hits']:add(raw[:a]+raw[a+x:b+x]+raw[b+g:])
            if options:
                info['path']=mode;break
        if not options and not raw[0]&6:
            from sameblock import solve
            r=info['diagonal']=solve(raw,n,c,g,step,phase)
            for a,x,b in r['hits']:add(raw[:a]+raw[a+x:b+x]+raw[b+g:])
            if options:info['path']='diagonal'
        cnt=(len(raw)-g-phase)//step+1
        triples=cnt*(cnt-1)//2*(g//step-1)
        if not options and triples<=50000 and triples*(n+len(raw)-g+1)<9000000000:
            r=info['exhaustive']=invoke(raw,'duo.exe',*params)
            for a,x,b in r['hits']:add(raw[:a]+raw[a+x:b+x]+raw[b+g:])
            if options:info['path']='exhaustive'
    if not options:return None,info
    v=options[0];validate(v,n,c);info['raw_sha256']=sha(v)
    return v,info
def fix(raw,n,c,g,phase,geometry=None,physical=None,origin=None):
    require(0<g<len(raw) and g%512==0 and n<=5000000 and len(raw)<=24000000 and len(raw)-g<=2000000,'unsupported gap')
    grids=[]
    if geometry and physical is not None:
        step,anchor=geometry
        if g%step==0 and physical>=anchor:grids.append((step,(anchor-physical)%step,'BPB'))
    grids.append((512,phase,'sector'))
    if not geometry and origin is not None and g%2048==0:
        grids.append((2048,(-origin)%2048,'coarser-alignment-hypothesis'))
    attempts=[]
    for step,ph,route in grids:
        v,info=grid_repair(raw,n,c,g,step,ph)
        if v is not None:
            info.update(route=route,prior=attempts)
            return v,info
        attempts.append(dict(step=step,route=route,errors=[r['error'] for r in info.values() if isinstance(r,dict) and 'error' in r]))
    raise ValueError('not recovered within scope: '+str(attempts))
def field_key(f,name):
    # bit 3: CRC/length may be zero at the start. Verify against the
    # descriptor at the exact calculated end rather than hunting a magic value.
    if f[2]&8:f=f[:10]+bytes(12)+f[22:]
    return f,name
def local_index(d):
    indexes={}
    for m in re.finditer(re.escape(L),d):
        p=m.start()
        if p+30>len(d):continue
        fn,extra=unpack('HH',d,p+26)
        if 0<fn<=2048 and p+30+fn+extra<=len(d):
            key=field_key(d[p+4:p+28],d[p+30:p+30+fn])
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
        require(0<fn<=2048 and not flags&0x2041 and method in (0,8) and total<=60000000 and size<=5000000,'unsupported member')
        key=field_key(d[q+6:q+30],d[q+46:q+46+fn])
        rows.append((z,key,crc,packed,size,method,flags))
        q+=46+fn+extra+desc
    require(q==e,'directory length')
    rows.sort()
    require(rows[0][0]==0,'nonzero first offset')
    pieces=[d[base:e+22+comment]]
    boundary=base;logical=offset
    for z,key,crc,packed,size,method,flags in rows[::-1]:
        jump=logical-z
        opts=index.get(key,[])
        ix=bisect.bisect_right(opts,boundary-jump)-1
        require(ix>=0 and jump>0,'no order-preserving header')
        p=opts[ix];fn,ex=unpack('HH',d,p+26)
        start=p+30+fn+ex;g=boundary-p-jump
        trailer=p+jump-start-packed
        require(g>=0 and trailer>=0,'local span')
        if flags&8:
            require(trailer in (12,16),'ZIP64 or ambiguous descriptor')
            values=unpack('III',d,p+14)
            require(all(v in (0,expected) for v,expected in zip(values,(crc,packed,size))),'contradictory local metadata')
            expect=(b'PK\x07\x08' if trailer==16 else b'')+struct.pack('<III',crc,packed,size)
            require(d[boundary-trailer:boundary]==expect,'bad data descriptor')
            info['descriptors']=info.get('descriptors',0)+1
        else:require(trailer==0,'local span')
        stop=boundary-trailer
        raw=d[start:stop]
        if g:
            require(method==8,'non-deflate gap')
            record=dict(start=start,stop=stop,observed=len(raw))
            info['repairs'].append(record)
            raw,stats=fix(raw,size,crc,g,(-start)%512,fat_geometry(d),start,z+start-p);record.update(stats)
        elif method==8:validate(raw,size,crc)
        else:require(len(raw)==size and zlib.crc32(raw)==crc,'stored member')
        pieces.append(d[p:start]+raw+d[stop:boundary])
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