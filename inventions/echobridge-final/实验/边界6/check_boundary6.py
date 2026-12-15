"""EB6 adversarial checks, Python 3.12 stdlib. Synthetic media, NOT independent disks.
Run: python check_boundary6.py /path/to/folder/containing/seek.py results.json --modes 01234
This test never opens a disk image. Specify a fresh destination.
"""
import argparse, collections, contextlib, hashlib, importlib.util, io, json, random
import struct, sys, tempfile, zlib
from pathlib import Path

G=4096
H=lambda b: hashlib.sha256(b).hexdigest()
U=lambda *x: struct.pack('<'+'I'*len(x),*x)
J=lambda *x: struct.pack('<'+'H'*len(x),*x)
MAGIC=b'\x1f\x8b\x08'
def need(x,msg):
    if not x:raise RuntimeError(str(msg))
def versions(p):
    return {fname:H((p/fname).read_bytes()) for fname in ('seek.py','seek.cpp','seek.dll','codebook.hpp')}
def header(extra=0,name=b'',comment=b'',hc=False):
    flags=4*bool(extra)+8*bool(name)+16*bool(comment)+2*bool(hc)
    h=MAGIC+bytes([flags])+bytes(6)
    if extra:h+=J(extra)+bytes(extra)
    if name:h+=name+b'\0'
    if comment:h+=comment+b'\0'
    return h+(J(zlib.crc32(h)&65535) if hc else b'')
def sized(n):
    need(12<n<=65547,n)
    return header(n-12)
def packet(plain,raw,h=header(),check=True):
    b=h+raw+U(zlib.crc32(plain),len(plain))
    if check:need(zlib.decompress(b,31)==plain,'bad fixture')
    return b
def stored(n,last=True):
    return bytes([int(last)])+J(n,65535^n)
def gzip_raw(d,level=6,strategy=0,flush=None):
    z=zlib.compressobj(level,zlib.DEFLATED,-15,8,strategy)
    if flush is None:return z.compress(d)+z.flush()
    return z.compress(d[:15000])+z.flush(flush)+z.compress(d[15000:])+z.flush()
def fixed(cross,short=False):
    # Emit an exact maximum-distance copy followed by overlapping distance-1 copies.
    # 8-bit literals put the start of code 285 at 3 mod 8. A cut 1,2,3 bytes later
    # falls inside the code, on the edge after the distance symbol, or in extra bits.
    data=bytearray()
    buf=n=0
    def write(a,k,big=False):
        nonlocal buf,n
        if big:a=int(f'{a:0{k}b}'[::-1],2)
        buf |= a<<n;n+=k
        while n>=8:data.append(buf&255);buf>>=8;n-=8
    write(3,3)
    d=(bytes(range(128))*256)[:32768-int(short)]
    codes=[int(f'{v+48:08b}'[::-1],2) for v in range(128)]
    for v in d:write(codes[v],8)
    write(197,8,True);write(29,5,True);write(8191,13)
    d+=d[:258]
    for _ in range(258):write(197,8,True);write(0,5,True)
    d+=d[-1:]*(258*258)
    write(0,7)
    if n:data.append(buf)
    return packet(d,bytes(data),sized(G-cross+int(short)),not short)
def flip(d,i):
    b=bytearray(d);b[i]^=1
    return bytes(b)

def fixtures():
    """identifier, bytes, max prefix, max gap, max right, checkpoint size."""
    r=random.Random(13935031)
    def cut(name,b,c=G,k=1,*,skew=0,step=512,limit=None,span=None):
        need(c<len(b) and c%G==0,name)
        d=b[:c]+r.randbytes(k*G)+b[c:]
        return name,d,c if limit is None else limit,(k+2)*G,(len(b)-c+skew if span is None else span),step
    for n in [8193,8194,8195,8196]:
        yield 'short_stored_header_'+str(n),sized(8191)+bytes(n-8191),2*G,G,G,512
    plain=b'A'*4084
    tail=stored(len(plain))+plain+U(zlib.crc32(plain),len(plain))
    image=sized(G)+stored(8186,False)+bytes(G-5)+tail
    yield 'short_header_after_valid_candidate',image,3*G,G,2*G,512
    for i in [1,2,3]:
        yield cut('fixed_cross_'+str(i),fixed(i),9*G,2,step=(32,512,8192)[i-1])
    yield cut('invalid_early_distance',fixed(3,True),9*G,2)
    plain=r.randbytes(35000)
    b=packet(plain,gzip_raw(plain,0))
    yield cut('stored_valid',b,3*G,4)
    yield cut('stored_short_budget',b,3*G,4,skew=-1)
    yield cut('stored_cut_inside_len',packet(plain,gzip_raw(plain,0),sized(G-2)))
    p=bytes(v%37 for v in r.randbytes(48000))
    dr=gzip_raw(p)
    need((dr[0]&6)==4,'expected dynamic')
    for n in [1,2,4,7,11,20,31,40,64,127]:
        yield cut('dynamic_header_'+str(n),packet(p,dr,sized(G-n)))
    for tag,h in [
        ('fextra',sized(2*G+123)),
        ('fname',header(name=b'n'*(G+91))),
        ('fcomment',header(comment=b'k'*(2*G+45))),
        ('fhcrc',header(name=b'n'*(G-12),hc=True)),
        ('all_flags',header(77,b'name',b'comment',True))
    ]:
        v=packet(p,dr,h)
        yield cut(tag,v,G,3,limit=3*G)
        if tag in ('all_flags','fhcrc'):yield cut(tag+'_bad',flip(v,len(h)-1),G,3,limit=3*G)
    v=packet(p,dr)
    yield cut('dynamic_exact',v,G,2)
    yield cut('dynamic_short_budget',v,G,2,skew=-1)
    yield cut('bad_crc',flip(v,-8),G,2)
    yield cut('bad_isize',flip(v,-1),G,2)
    yield cut('bad_payload',flip(v,G+111),G,2)
    yield cut('short_trailer',v[:-1],G,2)
    yield cut('zero_length',packet(b'',b'\x03\x00',sized(G)),G,1)
    for q in [zlib.Z_BLOCK,zlib.Z_SYNC_FLUSH,zlib.Z_FULL_FLUSH]:
        z=gzip_raw(p,flush=q)
        yield cut('later_block_'+str(q),packet(p,z),G,1,limit=3*G)
    # Candidate spans with varying budgets, including an exact block-end cut.
    d=b'0'*(G-15)
    yield cut('stored_then_dynamic',packet(d+p,stored(len(d),False)+d+dr))
    # Split only the CRC, the ISIZE or the final DEFLATE byte.
    for rem in [1,3,4,7,8,9]:
        n=G+rem-23
        y=b'S'*n
        yield cut('trailer_cross_'+str(rem),packet(y,stored(n)+y),span=8+rem)
    # Two physical tails produce the same bytes, and another pair produces
    # different bytes. A content hash does not identify a unique physical path.
    raw1=packet(b'x'*1100,stored(1100)+b'x'*1100,sized(G))
    raw2=packet(b'j'*1100,stored(1100)+b'j'*1100,sized(G))
    for tag,v2 in [('same',raw1),('different',raw2)]:
        image=raw1[:G]+r.randbytes(G)+raw1[G:].ljust(2*G,b'\x00')+v2[G:]
        yield 'repeated_tail_'+tag,image,G,3*G,G,512
    # Pipeline stressing convergences: valid stream; later jump starts inside the
    # shared coded payload. Invalid candidates must not suppress the valid one.
    for s in [32,512,8192]:
        d=fixed(3)
        image=d[:G]+r.randbytes(G)+d[G:]+bytes(G)
        yield 'suffix_cache_'+str(s),image,G,10*G,10*G,s
    # Two cuts exactly one page apart enter the same physical tail at the
    # same symbol boundary. For cut one the search may stop too soon, or
    # arrive with the right output count but the wrong CRC. Cut two must
    # still be examined, even if prior results share its length and endpoint.
    for last in (True,False):
        count=4*G+99
        word=int('{:08b}'.format(48+65)[::-1],2)
        bits=(2+int(last))|(int.from_bytes(bytes([word])*count,'little')<<3)
        nbits=10+8*count
        if not last:
            bits|=(3|(int.from_bytes(bytes([word])*43,'little')<<3))<<nbits
            nbits+=10+8*43
        raw=bits.to_bytes((nbits+7)//8,'little')
        f=packet(b'A'*(count+(0 if last else 43)),raw)
        alias=f[G:2*G]
        # Alter just one fixed literal without changing compressed or plain size.
        alt=flip(alias,55)
        for name,pg,budget in [('bound',alias,len(f)-2*G),('double',alias,len(f)-G),('crc_tie',alt,len(f)-G)]:
            img=f[:2*G]+pg+f[2*G:]
            for step in [32,512,8192]:
                yield 'confluence_%d_%s_%d'%(last,name,step),img,2*G,G,budget,step
    # Three tail candidates present at the right boundary. A candidate may
    # reach the true trailer by read-ahead just past its own span; it must
    # stay rejected. The same trailer is valid for a later candidate.
    for shift in [-1,0,1]:
        raw=fixed(1)
        img=raw[:G]+r.randbytes(3*G)+raw[G:]
        yield 'confluence_span_%d'%shift,img,G,3*G,len(raw)-G+shift,128
    for i in range(72):
        n=r.randrange(18000,54000);k=r.choice([4,21,64,128,256])
        d=bytes(x%k for x in r.randbytes(n))
        z=gzip_raw(d,r.choice([1,3,6,9]),r.choice([0,1,2,3,4]),r.choice([None,1,2,3,5]))
        b=packet(d,z,header(i*7,b'test',b'f',i%2))
        c=r.randint(1,min(4,(len(b)-31)//G))*G
        if i%4==0:b=flip(b,r.randrange(c,len(b)))
        yield cut('mixed_%03d'%i,b,c,r.choice([1,2,3]),step=r.choice([32,65,257,512,1024,8192]),limit=4*G)
    # Saturate the Python wrapper's first allocation. All possible later names
    # terminate at a 0 and refer to a valid short member. No hidden hash oracle.
    start=MAGIC+b'\x08'+bytes(6)+b'A'*(G*16-10)
    rest=b'\x00'+zlib.compress(b'Hi!',wbits=31)[10:]
    yield 'large_multiplicity',start+rest.ljust(G,b'\x00')*1024,16*G,1024*G,64*G,512

def oracle(d,L,JUMP,S):
    # Independently test every geometric candidate, including those that would
    # already fail during prefix parsing. No prefix copying or custom parser.
    total=0;good=[]
    for c in range(G,min(L,len(d)-1)+1,G):
        prefix=d[:c]
        for y in range(c+G,min(c+JUMP+1,len(d)),G):
            total+=1
            z=zlib.decompressobj(31)
            try:
                o=z.decompress(prefix)
                if z.eof:continue
                end=min(len(d),y+S)
                o+=z.decompress(d[y:end])
            except zlib.error:continue
            if not z.eof or z.unconsumed_tail:continue
            stop=end-len(z.unused_data)
            if stop<=y:continue
            raw=prefix+d[y:stop]
            good.append((c,y-c,len(raw),H(raw),H(o),len(o)))
    return total,sorted(good)

def digest(hits):
    return H(json.dumps(hits,separators=(',',':')).encode('ascii'))
def assess(engine,modes,r):
    name,d,l,g,s,t=r
    count,truth=oracle(d,l,g,s)
    if name.startswith('confluence_') and '_span_' not in name:
        need(len(truth)==(2 if '_double_' in name else 1),name)
    if name=='large_multiplicity':need(len(truth)==16383,name)
    if name.startswith(('fixed_cross','short_header_after_valid')):need(len(truth)==1,name)
    if name.startswith(('bad_','invalid_')) or name.endswith(('_bad','short_budget')):
        need(len(truth)==0,name)
    row=dict(test=name,input=H(d),bytes=len(d),geometry=count,solutions=len(truth),oracle=digest(truth),modes={})
    for mode in modes:
        try:
            event=engine.trial(d,l,g,s,mode,t)
            groups=sorted((v['cut'],v['jump'],v['size'],v['sha256'],v['output_sha256'],v['output_size']) for v in event['hits'])
            ent={'ok':groups==truth,'metrics':event['metrics']}
            if not ent['ok']:ent.update(got=digest(groups),amount=len(groups))
        except Exception as exc:ent={'ok':False,'error':repr(exc)}
        row['modes'][str(mode)]=ent
    if 3 in modes and 4 in modes:
        a,b=[row['modes'][str(k)].get('metrics')for k in (3,4)]
        row['counter_match_34']=bool(a) and a==b
    return row

def wrapper(engine,folder,modes):
    result={}
    with tempfile.TemporaryDirectory(dir=folder)as wd,contextlib.redirect_stdout(io.StringIO()):
        tmp=Path(wd)
        # Only a three-byte header at an aligned position. Scanner must not abort.
        image=tmp/'last.bin';out=tmp/'last.json';order=''.join(map(str,modes))
        image.write_bytes(bytes(G)+MAGIC)
        try:
            engine.run(image,out,order,G,G,G,512)
            j=json.loads(out.read_text('utf8'))
            result['short_image_tail']=len(j['cases'])==1 and not any(x['hits']for x in j['cases'][0]['runs'])
        except Exception:
            result['short_image_tail']=False
        path=tmp/'check.bin';dst=tmp/'check.json'
        path.write_bytes(MAGIC+bytes(12285))
        engine.run(path,dst,order,G,G,G,512)
        prev=json.loads(dst.read_text('utf8'))
        need(len(prev['cases'])==1,'setup resume')
        prev['cases'][0]['same']=False
        dst.write_text(json.dumps(prev))
        try:
            engine.run(path,dst,order,G,G,G,512)
        except (AssertionError,ValueError,RuntimeError):result['resume_disagreement']=True
        else:result['resume_disagreement']=False
    return result

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('engine',type=Path)
    ap.add_argument('result',type=Path)
    ap.add_argument('--modes',default='01234')
    a=ap.parse_args()
    need(sys.flags.optimize==0,'do not disable assertions')
    need(not a.result.exists(),'choose new output')
    modes=list(map(int,a.modes))
    need(len(modes)==len(set(modes))>0,'mode selection')
    p=a.engine.resolve();start=versions(p)
    sys.dont_write_bytecode=True
    spec=importlib.util.spec_from_file_location('isolated_seek6',p/'seek.py')
    engine=importlib.util.module_from_spec(spec);spec.loader.exec_module(engine)
    records=[]
    for test in fixtures():
        rec=assess(engine,modes,test);records.append(rec)
        status=[m for m,r in rec['modes'].items()if not r['ok']]
        if status:print('Mismatch or interruption:',rec['test'],status,flush=True)
    checks=wrapper(engine,a.result.parent,modes)
    totals={m:dict(collections.Counter()) for m in modes}
    for m in modes:
        hits=[x['modes'][str(m)]for x in records]
        c=collections.Counter()
        for q in hits:c.update(q.get('metrics',{}))
        totals[m]=dict(agree=sum(q['ok']for q in hits),errors=sum('error'in q for q in hits),
                       metrics={k:c[k]for k in ('tried','valid','hits','size_hit','invalid_hit','same_end','tokens','replays')})
    mismatches=[r['test']for r in records if any(not w['ok']for w in r['modes'].values())]
    stats=dict(total=len(records),geometry=sum(r['geometry']for r in records),
               positive=sum(r['solutions']>0 for r in records),
               solutions=sum(r['solutions']for r in records),
               mismatches=mismatches,checks=checks,modes=totals)
    ordinary=[r for r in records if r['test']!='large_multiplicity']
    stats['excluding_overflow_case']={'inputs':len(ordinary),
        'geometry':sum(r['geometry']for r in ordinary),'solutions':sum(r['solutions']for r in ordinary)}
    if 3 in modes and 4 in modes:
        stats['counter_match_34']=sum(r['counter_match_34']for r in records)
    need(start==versions(p),'engine changed while running')
    summary=dict(inputs=start,script_sha256=H(Path(__file__).read_bytes()),python=sys.version.split()[0],zlib=zlib.ZLIB_RUNTIME_VERSION,
                 kind='synthetic boundary tests; no source disk measured',summary=stats,records=records)
    with tempfile.NamedTemporaryFile(mode='w',encoding='ascii',dir=a.result.parent,delete=False) as tmp:
        json.dump(summary,tmp,separators=(',',':'))
    Path(tmp.name).rename(a.result)
    print(json.dumps(stats,indent=1))
    if mismatches or not all(checks.values()):raise SystemExit(1)
if __name__=='__main__':main()
