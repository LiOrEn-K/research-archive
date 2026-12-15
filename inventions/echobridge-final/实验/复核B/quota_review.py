"""Adversarial length controls for EB5. Independent of Mode 0..5 and timing.
Inputs: existing seams.py, its DLLs and the previously verified public-image
inventories / seam records. These are conditional tests with supplied prefix and
anchors. There is no whole-disk recovery claim. Assumes gzip member output <4 GiB.
"""
from pathlib import Path
import argparse,collections,hashlib,json,mmap,struct,sys,zlib
ROOT=Path(__file__).resolve().parent.parent

def require(ok,msg):
    if not ok:raise ValueError(msg)

def align(phase):
    # Produce only NONFINAL fixed Huffman blocks, length 10 (empty) or 19
    # (literal 144). The last block ends at the desired bit offset modulo 8.
    # Preserving physical byte phase matters for subsequent stored LEN/NLEN.
    bits=[];added=phase%2
    if added:bits+=[0,1,0]+[int(b)for b in format(400,'09b')]+[0]*7
    while len(bits)%8!=phase:bits+=[0,1,0]+[0]*7
    bits.extend([0]*(-len(bits)%8))
    return bytes(sum(b<<j for j,b in enumerate(bits[i:i+8]))for i in range(0,len(bits),8)),added

def length_from_disk(img,start,phase,prefix,limit_bytes):
    """No reference lengths, payload or file end. The anchor and prefix are given.
    Return available candidate N only; caller checks whether it really discriminates.
    A detected stream end by itself does not prove a valid file or a valid CRC.
    """
    injected,added=align(phase)
    z=zlib.decompressobj(-15,zdict=bytes(32768))
    pos=start;cap=min(start+limit_bytes,len(img));size=-added
    def result(status,**kv):
        return dict(status=status,fetched=pos-start,**kv)
    while pos<cap:
        old=pos;pos=min(pos+16384,cap);d=img[old:pos]
        if old==start and phase:
            d=injected[:-1]+bytes([injected[-1] | (d[0] & (256-(1<<phase)))])+d[1:]
        try:size+=len(z.decompress(d))
        except zlib.error:return result('syntax')
        if size>1073741824:return result('output_cap')
        if z.eof:
            end=pos-len(z.unused_data)
            if end+8>len(img):return result('truncated_trailer')
            n=struct.unpack_from('<I',img,end+4)[0]-prefix-size
            pos=max(pos,end+8)
            return result('eof',suffix_output=size,consumed=end-start,trailer=end,N=n)
    return result('input_cap')

def audit(path,records,limit_bytes):
    import seams
    j=json.loads(path.read_text(encoding='utf-8-sig'))
    file=path.parent/Path(j['image']).name
    image=path.parent.name if file.name.startswith('install') else file.stem
    saved=json.loads((records/(image+'.json')).read_text(encoding='utf-8-sig'))
    groups=[x for x in saved if x.get('key') and len(x['window']['native_ix'])>=3]
    by_inode=collections.defaultdict(list)
    for x in groups:
        require(x['image']==image,'wrong image');by_inode[x['inode']].append(x)
    out=[]
    with file.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as img:
        image_digest=hashlib.sha256(img).hexdigest()
        require(image_digest==j.get('sha256',j.get('image_sha256')),'image digest')
        for e in j['entries']:
            selected=by_inode[e['inode']]
            if not selected:continue
            data=b''.join(img[p:p+n]for p,n in e['runs'])
            require(hashlib.sha256(data).hexdigest()==e['sha256'],'gzip digest')
            require(0<e['output_size']<2**32,'ISIZE range')
            h=seams.header(data);raw=data[h:-8];del data
            cuts=[(x-h)*8 for x in seams.itertools.accumulate(n for p,n in e['runs'][:-1])]
            bl,oy,w=seams.blocks(raw,cuts,e['output_size']);del raw
            for row in selected:
                i=row['gap'];q=bl.index(row['startbit']);unit=row['unit'];origin=j['partition']
                hist=w[32768*i:32768*i+min(32768,oy[q])]
                x=row['p'];y=row['r'];L=x-(cuts[i]//8-bl[q]//8);R=y+((bl[q+1]+7)//8-cuts[i]//8)
                require(row['sha256']==e['sha256'] and x==sum(e['runs'][i]) and y==e['runs'][i+1][0],'bad reference')
                got=seams.group(img,L,R,bl[q]%8,-bl[q+1]%8,hist,unit,origin,False)
                require(len(got)==row['native'] and bl[q+1]==row['endbit'],'candidate mismatch')
                phase=bl[q+1]%8;start=R-int(phase!=0);meta=row['window']
                require(phase==meta['phase'],'bad phase')
                # The "bounded" credit is restricted to tests that already reach EOF.
                # The "extended" control additionally searches forward for the end.
                probe=length_from_disk(img,start,phase,oy[q],limit_bytes)
                # Scoring from here on. ISIZE alone is never accepted as a CRC.
                ref,=[v for v in got if v[:2]==(x,y)]
                require(ref[3]==oy[q+1]-oy[q],'bad output quota')
                ys=[v for v in got if v[3]==ref[3]]
                xs=[v for v in got if v[2]==ref[2]]
                both=[v for v in ys if v[2]==ref[2]]
                require(len(both)==row['strict'],'bad joint quota')
                viable=[v for v in got if v[3]==probe.get('N')]
                eof=probe.get('trailer')==sum(e['runs'][-1])-8
                if meta['final']:
                    require(eof and probe['suffix_output']==meta['n'] and ref in viable,'short assay EOF')
                out.append(dict(image=image,inode=e['inode'],file_sha256=e['sha256'],gap=i,key=row['key'],
                    phase=phase,bounded=meta['final'],final_jump=(i==len(cuts)-1),
                    native=len(got),oracle_N=len(ys),oracle_C=len(xs),oracle_both=len(both),
                    complete_windows=len(meta['native_ix']),bounded_input=(meta['stop']+7)//8,
                    observed=probe,at_true_trailer=eof,matched=len(viable),includes_truth=ref in viable))
    require(len(out)==len(groups),'unscored groups')
    return dict(image=image,sha256=image_digest,rows=out)

def summary(rows):
    return dict(groups=len(rows),files=len({(r['image'],r['inode'])for r in rows}),
      contents=len({r['file_sha256']for r in rows}),
      totals={k:sum(r[k]for r in rows)for k in ('native','oracle_N','oracle_C','oracle_both','complete_windows','bounded_input')},
      fetched=sum(r['observed']['fetched']for r in rows),
      status=dict(collections.Counter(r['observed']['status'] for r in rows)),
      true_trailers=sum(r['at_true_trailer'] for r in rows),
      unique_correct=sum(r['includes_truth']and r['matched']==1 for r in rows),
      unique_wrong=sum(not r['includes_truth']and r['matched']==1 for r in rows))

if __name__=='__main__':
    if not __debug__:raise SystemExit('Run Python without -O')
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--engine',type=Path,default=ROOT/'交付')
    a.add_argument('--records',type=Path,default=ROOT/'交付'/'seams')
    a.add_argument('--limit-mib',type=int,default=128)
    a.add_argument('output',type=Path)
    a.add_argument('inventory',type=Path,nargs='+')
    o=a.parse_args();require(not o.output.exists(),'choose another output')
    sys.path.insert(0,str(o.engine.resolve()))
    batches=[]
    for source in o.inventory:
        b=audit(source,o.records,o.limit_mib*1048576);batches.append(b)
        print(b['image'],len(b['rows']),flush=True)
    rows=[r for b in batches for r in b['rows']]
    require(len(set(r['image'] for r in batches))==len(batches),'repeated source')
    groups={'all':rows,'bounded':[r for r in rows if r['bounded']],
        'last_physical_jump':[r for r in rows if r['final_jump']],
        'found_true_end':[r for r in rows if r['at_true_trailer']]}
    summaries={k:summary(v) for k,v in groups.items()};print(json.dumps(summaries))
    res=dict(limit_mib=o.limit_mib,engine_sha256={n:hashlib.sha256((o.engine/n).read_bytes()).hexdigest()
        for n in ('seams.py','graph.py','locate.dll','edges.dll')},summaries=summaries,batches=batches)
    tmp=o.output.with_suffix('.tmp')
    with tmp.open('x',encoding='utf8')as f:json.dump(res,f,indent=1)
    tmp.replace(o.output)
