"""Exact ideal full-directory baselines. Run from the Q4 data directory, Python 3.12.
No import from the decoder. Authority: per-wheel length and SHA-256. A fresh
compressed byte string must be covered at least once as a whole occurrence.
Other copies, old bodies, local headers and RECORD are free to synthesize.
All range endpoints are half open. One CEN read counts all bytes to EOF.
"""
import csv,hashlib,io,itertools,json,math,os,struct,sys,zipfile
from collections import Counter
from pathlib import Path

DATA=Path(__file__).resolve().parent.parent/'工作'
if not (DATA/'dev.json').is_file(): DATA=Path.cwd()
DEFAULT=('dev','holdA','holdB','cohort','live','next','history','awsnew')
INF=10**25
def check(x,why):
    if not x:raise AssertionError(why)
def read(p):return json.loads(p.read_text('utf-8-sig'))
def pairs(group):
    for p,versions in read(DATA/(group+'.json')).items():
        for a,b in zip(versions,versions[1:]):
            if group=='holdB' and [a,b]==read(DATA/'dev.json').get(p):continue
            yield p,a,b
def get(p,ver):
    rec=read(DATA/'inputs'/f'{p}_{ver}.json')
    path=next((DATA/k/rec['file'] for k in ('inputs','net') if (DATA/k/rec['file']).is_file()),None)
    if path is None:raise FileNotFoundError(rec['file'])
    data=path.read_bytes()
    check(len(data)==rec['size'] and hashlib.sha256(data).hexdigest()==rec['sha'],'bad input')
    return data
def members(image):
    with zipfile.ZipFile(io.BytesIO(image)) as z:
        items=sorted(z.infolist(),key=lambda i:i.header_offset)
        c=z.start_dir
    check(image[c:c+4]==b'PK\x01\x02' and items[-1].filename.endswith('.dist-info/RECORD'),'layout')
    end=0;out=[]
    for i in items:
        a=i.header_offset
        check(end<=a and image[a:a+4]==b'PK\x03\x04','LFH position')
        u,t=struct.unpack_from('<HH',image,a+26)
        start=a+30+u+t
        end=start+i.compress_size
        check(end<=c,'compressed member overlaps directory')
        out.append((start,end,image[start:end]))
    return c,out

def exact(events,cen,eof,k=10):
    """Pick one whole body per new class, in physical order. Dynamic state:
    active selected classes, interval count -> min cost P, min (cost-last_end) Q.
    A new interval [a,b) costs P+b-a. Extending the last costs Q+b.
    P and Q need not be attained by the same history. Expire a bit at its
    last occurrence, disallowing omission of an unselected last occurrence.
    The final CEN either has a dedicated request, or shares the final range.
    """
    check(k>=2 and 0<=cen<eof,'limit')
    counts=Counter(x for a,b,x in events)
    bit={x:1<<i for i,(x,n) in enumerate((v for v in counts.items() if v[1]>1))}
    dp={(0,0):(0,INF)};peak=1;prev=0
    for a,b,x in events:
        check(prev<=a<b<=cen,'bad intervals');prev=b
        counts[x]-=1;last=counts[x]==0;flag=bit.get(x,0);nxt={}
        def update(state,P,Q):
            p,q=nxt.get(state,(INF,INF));nxt[state]=(min(P,p),min(Q,q))
        for (seen,num),(cost,open_cost) in dp.items():
            if flag&seen:
                update((seen^flag if last else seen,num),cost,open_cost);continue
            if not last: update((seen,num),cost,open_cost)
            chosen=seen if last else seen|flag
            if num>0:update((chosen,num),open_cost+b,open_cost)
            if num<k:update((chosen,num+1),cost+b-a,cost-a)
        dp=nxt;peak=max(peak,len(dp))
    check(all(seen==0 for seen,num in dp),'unresolved class')
    separate=min(p for (_,num),(p,q) in dp.items() if num<k)+eof-cen
    fused=min(separate,min(q for p,q in dp.values())+eof)
    return separate,fused,peak

def cut(intervals,k):
    seq=sorted(intervals)
    if not seq:return 0
    gaps=sorted((b-a for (_,a),(b,_) in zip(seq,seq[1:])),reverse=True)
    return seq[-1][1]-seq[0][0]-sum(gaps[:k-1])
def brute(events,c,n,k):
    classes={}
    for l,r,x in events:classes.setdefault(x,[]).append((l,r))
    floors=[INF,INF]
    for chosen in itertools.product(*classes.values()):
        floors[0]=min(floors[0],cut(chosen,k-1)+n-c)
        floors[1]=min(floors[1],cut(chosen+((c,n),),k))
    return tuple(floors)
def branch(events,c,n,k):
    """Exact branch-and-bound: force singletons, cover with largest-gap cuts,
    then branch only on a class not yet hit by that optimistic cover. Each
    branch forces one possible occurrence. Ignoring the other classes yields
    a lower bound, while any feasible current cover is a certificate."""
    import bisect
    classes={}
    for l,r,x in events:classes.setdefault(x,[]).append((l,r))
    forced=[v[0] for v in classes.values() if len(v)==1]
    remaining=[v for v in classes.values() if len(v)>1]
    def solve(forced,cap):
        visits=0
        best=min(cut(forced+[v[j] for v in remaining],cap) for j in (0,-1))
        def cover(seq):
            seq=sorted(seq)
            split=sorted(range(1,len(seq)),key=lambda i:seq[i-1][1]-seq[i][0])[:cap-1]
            edges=[0]+sorted(split)+[len(seq)]
            spans=[(seq[a][0],seq[b-1][1]) for a,b in zip(edges,edges[1:]) if a<b]
            return sum(b-a for a,b in spans),spans
        def search(seq,lb,spans):
            nonlocal best,visits
            visits+=1
            if lb>=best:return
            def hit(x):
                i=bisect.bisect_right(spans,(x[0],INF))-1
                return i>=0 and spans[i][1]>=x[1]
            misses=[v for v in remaining if not any(map(hit,v))]
            if not misses:
                best=lb;return
            # Prefer a class with a high minimum incremental cost.
            children=None;score=-1
            for v in misses:
                cand=sorted((*cover(seq+[x]),x) for x in v)
                if cand[0][0]>=best:return
                if cand[0][0]>score:children=cand;score=cand[0][0]
            for cost,plan,x in children:
                if cost<best:search(seq+[x],cost,plan)
        search(forced,*cover(forced))
        return best,visits
    sep,u=solve(forced,k-1);fused,v=solve(forced+[(c,n)],k)
    return sep+n-c,fused,u+v
def width(events):
    cnt=Counter(x for l,r,x in events);active=set();w=0
    for l,r,x in events:
        cnt[x]-=1;active.add(x)
        if cnt[x]==0:active.remove(x)
        w=max(w,len(active))
    return w
def tests():
    # Enumerate every ordered partition up to 7 members (canonical class IDs).
    def codes(n,t=()):
        if len(t)==n:yield t;return
        for v in range(max(t,default=-1)+2):yield from codes(n,t+(v,))
    cases=0
    for n in range(8):
        for code in codes(n):
            at=0;events=[]
            for j,x in enumerate(code):
                a=at+(19*j+n+x)%13;at=a+1+2*x;events.append((a,at,x))
            c=at+(n%3)
            for k in (2,3,4,10):
                check(exact(events,c,c+90,k)[:2]==branch(events,c,c+90,k)[:2]==brute(events,c,c+90,k),'exhaustive test failed')
                cases+=1
    return cases

def run(group,p,a,b):
    old=get(p,a);target=get(p,b)
    prev={d for i,j,d in members(old)[1]}
    c,allitems=members(target)
    n=len(target);events=[];mapping={}
    for l,r,d in allitems[:-1]:
        if l<r and d not in prev:events.append((l,r,mapping.setdefault(d,len(mapping))))
    counts=Counter(x for l,r,x in events)
    choices=math.prod(counts.values())
    basic=n-c+cut([(l,r) for l,r,x in events],9)
    separate,fused,visits=branch(events,c,n,10)
    peak=''
    if width(events)<=12:
        u,v,peak=exact(events,c,n);check((u,v)==(separate,fused),'branch/DP mismatch')
    check(n>=basic>=separate>=fused>=n-c+sum(len(d) for d in mapping),'inconsistent lower bound')
    audit=choices*max(1,len(mapping))<=700000
    if audit:check((separate,fused)==brute(events,c,n,10),'real exhaustive test failed')
    return dict(group=group,name=p,prev=a,to=b,full=n,directory=n-c,CEN=basic,CENstar=separate,CENfused=fused,
        missing_bodies=len(events),missing_classes=len(mapping),duplicate_classes=sum(x>1 for x in counts.values()),
        representative_combinations=choices,peak_states=peak,branch_nodes=visits,active_repeat_width=width(events),exact=True,brute_checked=audit,sha256=hashlib.sha256(target).hexdigest())
if __name__=='__main__':
    print('exhaustive cases',tests(),flush=True)
    rows=[]
    for group in (sys.argv[1:] or DEFAULT):
        sub=[run(group,*pair) for pair in pairs(group)]
        print(group,len(sub),{k:sum(i[k] for i in sub) for k in ['CEN','CENstar','CENfused']},'brute',sum(i['brute_checked'] for i in sub),flush=True)
        rows.extend(sub)
    if len(sys.argv)==1:
        buf=io.StringIO(newline='');w=csv.DictWriter(buf,rows[0]);w.writeheader();w.writerows(rows)
        Path(__file__).with_name('censtar.csv').write_bytes(buf.getvalue().encode('utf-8-sig'))
