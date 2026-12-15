"""Counterfactual for the unresolved fresh tcpdump pair.
The case was chosen after seeing the F2 results. Test widths 1..6, not the true cuts.
No F2 alignment, bit phase, or original patch is supplied to the reconstruction.
"""
from simple2 import *
from fresh import dataset

def render(state,before,right,data):
    p,H,h,m=state
    keep=8*len(before)-p
    low=int.from_bytes(before[p//8:],'little')>>(p%8)
    high=int.from_bytes(right[:8],'little')
    guess=closebit(transcribe(H,data,9),h,keep+4096,keep,low,high)
    return guess[0] if guess else None

def trial(arg):
    (x,y,m,po),width=arg
    c,f=13312,14336
    donor=plain(extract(y))
    with (root/x['image']).open('rb',buffering=0)as w:
        md5=verify_manifest(w,x,m)
        a=physical(w,x['runs'],0,c)
        b=physical(w,x['runs'],c+512,f)
        z=physical(w,x['runs'],f+512,x['size'])
        ctx=next(contexts(a,[c]))[1]
        p,H,_,_=ctx
        locs=list(dict.fromkeys(list(positions(H,donor))+anchor(H,donor)))
        stats=collections.Counter()
        first={}
        for loc in locs:
            d=donor[loc:loc+6144+width]
            for i in range(min(6144,len(d)-width)+1):
                stats['cuts']+=1
                if i and d[i-1]==d[i+width-1]:continue
                stats['recode']+=1
                patch=render(ctx,a,b,d[:i]+d[i+width:])
                if patch:
                    stats['admitted']+=1
                    first.setdefault(patch,(loc,i))
        candidates_found=[]
        for u,(loc,i) in first.items():
            part=a+u+b
            try:
                dec=zlib.decompressobj(31)
                dec.decompress(part,33554433)
                if dec.unconsumed_tail or dec.eof:continue
            except zlib.error:continue
            stats['stream']+=1
            ctx2=next(contexts(part,[f]))[1]
            if not ctx2:continue
            H2=ctx2[1]
            anchors=list(dict.fromkeys(list(positions(H2,donor))+anchor(H2,donor)))
            if not anchors:continue
            stats['with_anchor']+=1
            sc=collections.Counter()
            for v,meta in solve(part,z,donor,ctx2,sc):
                candidates_found.append(('secondF1',u,v,loc,i,meta['op']))
            stats['F1_maps']+=sc['maps']
            # A normal positional correction: test donor continuation at +0 to +6.
            for base in anchors:
                for skip in range(7):
                    pos=base+skip
                    stats['shift_trials']+=1
                    v=render(ctx2,part,z,donor[pos:pos+6144])
                    if v:
                        try:plain(part+v+z)
                        except (ValueError,zlib.error):continue
                        candidates_found.append(('secondShift',u,v,loc,i,skip))
        flagged=[e for e in candidates_found if hashlib.md5(a+e[1]+b+e[2]+z).hexdigest()==md5]
        truth=physical(w,x['runs'],0,x['size'])
    must(hd(truth)==x['sha256'] and hashlib.md5(truth).hexdigest()==md5)
    must(len(flagged)==sum(a+t[1]+b+t[2]+z==truth for t in candidates_found))
    wins=[]
    for method,u,v,loc,i,event in flagged:
        must(a+u+b+v+z==truth)
        wins.append([method,loc,i,event])
    return dict(path=x['path'],sha=x['sha256'],cuts=[c,f],width=width,stats=stats,first_count=len(first),first_exact=truth[c:c+512]in first,gzip=len(candidates_found),wins=wins)
if __name__=='__main__':
    cases=[item for item in dataset()if item[0]['path']=='/usr/share/man/man8/tcpdump.8.gz']
    must(len(cases)==1)
    with concurrent.futures.ProcessPoolExecutor(4)as pool:
        for rec in pool.map(trial,[(cases[0],i)for i in (4,1,2,3,5,6)]):
            print(json.dumps(rec),flush=True)
