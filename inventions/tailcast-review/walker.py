"""Sequential comparator for Q3; run with Python 3.12 in the data workdir.
The only modified section of sparse() is plan + probe + gap transfer. The
prefix/suffix, dense guard, LFH generation and final hash use local q3.py.
This is local replay, not a second live measurement. No wheel code runs.
"""
import csv,io,inspect,os,sys,zipfile,json
from pathlib import Path
wd=Path(__file__).resolve().parent.parent/'工作'
if not (wd/'q3.py').is_file(): wd=Path.cwd()
sys.path.insert(0,str(wd))
import q3 as q
from bench3 import pairs,meta
from q3 import must,u32
Q3_SHA='cf1599cb57d4251b537dcfa3454d4b749794be50dd13a8304e0fe42359da7656'
must(q.sha(Path(q.__file__).read_bytes())==Q3_SHA,'Q3 version changed')
POLICIES=('ratio','pad','scaled','upper')
def scan(pool,stats,side,pos,virt,ln,unknown,names,meta,rows,first,pref):
    # Each policy infers the next fetch from known fields, never from withheld bytes.
    # Predict a same-name member's new CL by its old compressed-to-raw ratio.
    # For an unfamiliar name use the old archive ratio. 'pad' adds 10%+8 bytes.
    # 'scaled' apportions the observed total residual CL; 'upper' uses raw+margin.
    hist,avg=pool.hist
    if not unknown:
        stats['model_bytes']=pool.bytes
        return
    out=bytearray(pos)
    H={i:30+len(names[i]) for i in unknown}
    fixed={i:u32(meta(i),20) for i in unknown if i>=first}
    estimate={}
    for i in unknown:
        sz=int(rows[i][2])
        est=sz*hist.get(names[i],avg)
        if side=='pad': est=est*1.1+8
        if side=='upper': est=sz+12+5*(sz//16384)
        estimate[i]=max(2,round(est))
    gaps=[pref[j]-pref[i+1] for i,j in zip(unknown,unknown[1:])]
    rank=sorted(range(len(gaps)),key=lambda k:-gaps[k])
    at=pref[unknown[0]]
    end=pos-(pref[-1]-pref[unknown[-1]+1])
    top=0
    for k,i in enumerate(unknown):
        while True:
            if top>=at+30:
                must(out[at:at+4]==b'PK\x03\x04','local header')
                fixed[i]=u32(out,at+18)
            if i in fixed and top>=at+H[i]+fixed[i]:
                b=at+H[i]+fixed[i]
                must(out[at:at+4]==b'PK\x03\x04' and out[at+30:at+H[i]]==names[i] and u32(out,at+18)==fixed[i],'unexpected member')
                virt[i]=bytes(out[at:b])
                at=b+(gaps[k] if k<len(gaps) else 0)
                break
            left=pool.cap-len(pool.log)
            must(left>0,'no data request left')
            # Preserve the largest available skipped gaps; if a short read costs
            # one extra request, dynamically coalesce the least useful split.
            keep=[r for r in rank if r>=k and gaps[r]>0][:left-1]
            last=min(keep) if keep else len(unknown)-1
            lo=max(top,at)
            if last==len(unknown)-1:
                hi=end
            else:
                future=unknown[k:]
                group=unknown[k:last+1]
                free=[j for j in future if j not in fixed]
                room=end-at-sum(gaps[k:])-sum(H[j]+fixed.get(j,0) for j in future)
                must(room>=0,'negative residual')
                # If all unknown lengths lie in this group its total is EXACT.
                if not free or free[-1]<=group[-1]:
                    payload=room
                elif side=='scaled':
                    payload=round(room*sum(estimate[j] for j in group if j not in fixed)/sum(estimate[j] for j in free))
                else:
                    payload=sum(estimate[j] for j in group if j not in fixed)
                hi=at+sum(H[j]+fixed.get(j,0) for j in group)+sum(gaps[k:last])+payload
                hi=min(end,max(hi,at+30,lo+1))
            must(lo<hi<=end,'bad span')
            out[lo:hi]=pool.get(lo,hi,'顺序前扫')
            top=hi
    must(at==end,'unexpected span')
    stats.update(model_bytes=pool.bytes)

def derive():
    src=inspect.getsource(q.sparse)
    prefix=src[:src.index('    plan=choose(')]
    suffix=src[src.index('    virt[-1]=rec'):]
    # Local trusted Python source ONLY; no data is interpolated here.
    patched=prefix+'    scan(pool,stats,side,pos,virt,ln,unknown,names,meta,rows,first,pref)\n'+suffix
    env={**vars(q),'scan':scan}
    exec(compile(patched,'q3+sweep','exec'),env)
    return env['sparse']
walker=derive()
def get(name,version):
    rec=meta(name,version)
    d=next((Path(folder)/rec['file']).read_bytes() for folder in ('inputs','net') if (Path(folder)/rec['file']).is_file())
    must(len(d)==rec['size'] and q.sha(d)==rec['sha'],'unverified input')
    return d
def run(group,name,a,b):
    old=get(name,a);new=get(name,b);t=meta(name,b)
    reader=lambda l,r:new[l:r]
    row=dict(group=group,name=name,prev=a,to=b,full=len(new))
    qdata,info=q.restore(old,len(new),t['sha'],reader,allow_fill=True)
    must(qdata==new,'reference mismatch')
    row.update(route=info['route'],joint=info['bytes'],req=info['req'])
    source=q.verified_old(old)
    sparse=(source[1]==1 and source[3] and q.find_record(old)[2]>=4096)
    with zipfile.ZipFile(io.BytesIO(old)) as z:
        items=z.infolist()
        hist=({i.filename.encode():i.compress_size/max(1,i.file_size) for i in items},sum(i.compress_size for i in items)/max(1,sum(i.file_size for i in items)))
    costs=[]
    row['witness_calls']=sum(why=='跨段目录观测' for a,b,why,_ in info['log'])
    row['payload_calls']=sum(why=='差异区间' for a,b,why,_ in info['log'])
    row['round_bound']=info['req']-max(0,row['witness_calls']-1)-max(0,row['payload_calls']-1)
    for strategy in POLICIES:
        pool=q.Pool(t['size'],reader,10);pool.hist=hist
        stats={}
        try:
            if not sparse:
                # No scanning on the direct route: retain Q3's exact branch.
                must(row['route']=='direct' and info['req']<=10,'direct failed')
                cost,calls,status=info['bytes'],info['req'],'shared'
            else:
                result=walker(pool,source,stats,strategy)
                must(q.sha(result)==t['sha'] and result==new,'wrong hash')
                must(not any('观测' in entry[2] for entry in pool.log),'index witness')
                must(len(pool.log)<=10,'exceeded budget')
                cost,calls,status=pool.bytes,len(pool.log),'dense' if 'skip' in stats else 'ok'
            costs.append(cost)
        except q.Stop as err:
            cost,calls,status='',len(pool.log),'failed: '+str(err)
        row[strategy]=cost
        row[strategy+'_req']=calls
        row[strategy+'_status']=status
        row[strategy+'_received']=pool.bytes if sparse else info['bytes']
    row['posthoc_best']=min(costs) if costs else ''
    row['posthoc_minus_joint']=min(costs)-row['joint'] if costs else ''
    row['source_sha256']=q.sha(Path(q.__file__).read_bytes())
    return row

if __name__=='__main__':
    os.chdir(wd)
    rows=[]
    for group in ('live','dev','holdA','holdB','cohort','next'):
        for v in pairs(group):
            r=run(group,*v);rows.append(r)
            print(group,*v,r['joint'],*((r[k],r[k+'_req']) for k in POLICIES),r['posthoc_minus_joint'],flush=True)
    dest=Path(__file__).with_name('walk.csv')
    buf=io.StringIO(newline='')
    writer=csv.DictWriter(buf,rows[0].keys());writer.writeheader();writer.writerows(rows)
    if any(r['source_sha256']!=Q3_SHA for r in rows):raise RuntimeError('q3 changed; rerun')
    for group in sorted(set(r['group'] for r in rows)):
        g=[r for r in rows if r['group']==group]
        print(group,len(g),{j:sum(r[j] for r in g) if all(r[j]!='' for r in g) else 'failed' for j in ('joint',*POLICIES,'posthoc_best','req','round_bound')})
    with dest.open('w',encoding='utf-8-sig',newline='') as f:f.write(buf.getvalue())
