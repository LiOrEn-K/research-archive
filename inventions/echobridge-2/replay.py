"""Prospective FAT16 replay - one independent trial for each image.
Inputs are ZIP bytes; this script never imports code from any wheel."""
from recover import *
import argparse,sys,time,random,legacy
def make(d,v,folder,external=None):
    from pyfatfs.PyFat import PyFat
    from pyfatfs.PyFatFS import PyFatFS
    with zipfile.ZipFile(io.BytesIO(d)) as z:
        member=max([e for e in z.infolist() if e.compress_type==8 and e.compress_size<=2000000 and e.file_size<=5000000],key=lambda e:e.compress_size)
        start=member.header_offset+30+sum(unpack('HH',d,member.header_offset+26))
        width=member.compress_size
    a,b,s,t=v
    p=start+width*a//100;q=start+width*b//100
    image=folder/'media.dd';image.touch(exist_ok=False)
    # Use actual payload bytes, not full replicated ZIP headers.
    fill=d[start:start+width]
    fill=fill*((s+t)//len(fill)+1)
    if external is not None:
        require(len(external)>=s+t,"external filler")
        fill=external[:s+t]
    fat=PyFat();fat.mkfs(str(image),PyFat.FAT_TYPE_FAT16,32<<20,volume_id=91431);fat.close()
    with PyFatFS(str(image)) as fs:
        fs.writebytes('R.ZIP',d[:p]);fs.writebytes('F1.BIN',fill[:s])
        with fs.openbin('R.ZIP','a') as h:h.write(d[p:q])
        fs.writebytes('F2.BIN',fill[s:s+t])
        with fs.openbin('R.ZIP','a') as h:h.write(d[q:])
        require(fs.readbytes('R.ZIP')==d,'FS failure')
        first=fs.fs.root_dir.get_entry('R.ZIP').get_cluster()
        chain=list(fs.fs.get_cluster_chain(first));cb=fs.fs.bytes_per_cluster
        jumps=[[j+1,chain[j],v] for j,v in enumerate(chain[1:]) if v!=chain[j]+1]
        pos=fs.fs.get_data_cluster_address(first)
    return image.read_bytes(),dict(cb=cb,jumps=jumps,physical=pos,logical=start,width=width,n=member.file_size,c='%08x'%member.CRC)
def runone(medium,d,truth,key,trial,output,full):
    stamp=time.perf_counter()
    results=scan(medium) # ONLY the image is passed to the recovery module
    elapsed=1000*(time.perf_counter()-stamp)
    sols=[b for r,b in results if b is not None]
    previous=legacy.scan(medium)
    pre_sols=[b for _,b in previous if b is not None]
    row=dict(project=key,layout=trial,chain=truth,exact=(len(sols)==1 and sols[0]==d),ms=elapsed,results=[r for r,b in results],
        old_scan=len(pre_sols)==1 and pre_sols[0]==d,old_errors=[r['error'] for r,v in previous if v is None])
    if len(truth['jumps'])!=2:
        row['category']='not_two_jumps'
        return row
    (m1,old1,new1),(m2,old2,new2)=truth['jumps']
    size=truth['cb'];l=truth['logical'];w=truth['width']
    a=m1*size-l;b=m2*size-l;x=(new1-old1-1)*size;G=x+(new2-old2-1)*size
    anchor=truth['physical']+l
    row.update(category='two_inside' if 0<=a<b<=w else 'spills_to_next_member',anchor=anchor,expected=[a,x,b],total=G)
    if row['category']!='two_inside':return row
    block=medium[anchor:anchor+w+G];original=d[l:l+w]
    require(block[:a]+block[a+x:b+x]+block[b+G:]==original,'chain inconsistency')
    # Independent member-level controls use the same oracle span, size & checksum;
    # neither solver gets the cut coordinates or the split lengths.
    row['raw_sha']=sha(block)
    modes={'old':('duo',[]),'new':('seam',[3]),'baseline':('baseline',[500]),'joined':('joined',[1])}
    if full:modes.update(nomerge=('seam',[1]),nocache=('seam',[2]),merged=('seam',[0]))
    grid=[512,size]
    rng=random.Random(key+str(trial));row['controls']={}
    for g in grid:
        summary=row['controls'][str(g)]={}
        order=list(modes);rng.shuffle(order)
        args=[truth['n'],truth['c'],G,g,(-l)%g if g==size else (-anchor)%g]
        for k in order:
            exe,extra=modes[k]
            try:r=invoke(block,exe+'.exe',*args,*extra)
            except (ValueError,subprocess.TimeoutExpired) as er:
                summary[k]=dict(error=str(er));continue
            out={sha(block[:i]+block[i+t:j+t]+block[j+G:]) for i,t,j in r['hits']}
            summary[k]=dict(**r,exact=(out=={sha(original)}),chain_hit=[a,x,b] in r['hits'])
        try:
            v,info=grid_repair(block,truth['n'],int(truth['c'],16),G,g,args[-1])
            summary['system']=dict(exact=(v==original),method=info.get('path'),inner=sum(v.get('ms',0) for v in info.values() if isinstance(v,dict)))
        except ValueError as ex:summary['system']=dict(exact=False,error=str(ex))
    return row
def batch(data,group,full):
    pubs=json.loads((P/'sources.json').read_text(encoding='utf8'))
    protocol=json.loads((P/'protocol.json').read_text(encoding='utf8'))
    rows=[]
    for key in protocol['cohorts'][group]:
        v=next(r for r in pubs if r['project']==key)
        d=(data/v['file']).read_bytes();require(sha(d)==v['sha'],'source digest')
        for i,layout in enumerate(protocol['schedules']):
            with tempfile.TemporaryDirectory() as t:
                medium,truth=make(d,layout,Path(t))
                row=runone(medium,d,truth,key,i,None,full)
            rows.append(row);label=row.get('controls',{}).get('512',{})
            print(key,i,row['category'],row['exact'],{k: int(a.get('exact',False)) for k,a in label.items()},flush=True)
    return rows
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('sources',type=Path);ap.add_argument('group',choices=['study','reserved']);ap.add_argument('log',type=Path)
    ap.add_argument('--full',action='store_true',help='extra ablations and known FAT cluster grid')
    a=ap.parse_args()
    require(not a.log.exists(),'choose a new result name')
    rows=batch(a.sources,a.group,a.full)
    with a.log.open('x',encoding='utf8') as f:json.dump(rows,f,indent=1)