"""No-target-body timestamp controls for the blind series. Python 3.12.
All compressed data, layout and other fields, even times of newly added
members, are treated as free. Canonical paths align old/new distribution
roots. An exact whole-archive shift is possible iff every matched member
needs the same displacement in Gregorian civil seconds. This test covers
all possible choices of up to eleven global shifts, including hindsight.
Not a test of arbitrary per-file or per-group predictors.
"""
from collections import Counter,defaultdict
from datetime import datetime,timezone
import csv,hashlib,io,json,struct,sys,zipfile
from pathlib import Path

DATA=Path(__file__).resolve().parent.parent/'工作'
if not (DATA/'blindA.json').is_file():DATA=Path.cwd()
GROUPS=('blindA','blindB','blindC')
def check(ok,msg):
    if not ok:raise ValueError(msg)
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def stamp(dt):
    return (dt.toordinal()*86400+dt.hour*3600+dt.minute*60+dt.second)
def upload(dt):
    value=datetime.fromisoformat(dt).astimezone(timezone.utc)
    return stamp(value)//2*2
def source(name,v):
    m=read(DATA/'inputs'/f'{name}_{v}.json')
    loc=next((p for folder in ('net','inputs') if (p:=DATA/folder/m['file']).is_file()),None)
    if not loc and name=='awscli' and v=='1.42.36' and (DATA/'correct36.whl').is_file():loc=DATA/'correct36.whl'
    if not loc:raise FileNotFoundError(m['file'])
    d=loc.read_bytes()
    check(len(d)==m['size'] and hashlib.sha256(d).hexdigest()==m['sha'],'official digest')
    values={}
    with zipfile.ZipFile(io.BytesIO(d)) as z:
        info=z.infolist()
        root=info[-1].filename.removesuffix('.dist-info/RECORD')
        check(root.endswith('-'+v) and info[-1].filename==root+'.dist-info/RECORD','unexpected root')
        for member in info:
            # Require equality between the local and central timestamps.
            a=member.header_offset
            check(d[a:a+4]==b'PK\x03\x04','not a local file header')
            t,day=struct.unpack_from('<HH',d,a+10)
            dt=datetime(1980+(day>>9),(day>>5)&15,day&31,t>>11,(t>>5)&63,2*(t&31))
            check(dt==datetime(*member.date_time),'ZIP timestamp copies differ')
            path=member.filename
            if path.startswith((root+'.dist-info/',root+'.data/')):
                path='DIST'+path[len(root):]
            check(path not in values,'non-unique path')
            values[path]=stamp(dt)
    return m,values

def compare(group,p,a,b):
    om,x=source(p,a);nm,y=source(p,b)
    shared=[k for k in y if k in x]
    check(shared,'no shared path')
    first=next(iter(x));last='DIST.dist-info/RECORD'
    wrong=lambda cnt,d:sum(cnt.values())-cnt[d]
    needed={k:y[k]-x[k] for k in shared};deltas=Counter(needed.values())
    n=len(shared);shift=upload(nm['time'])-upload(om['time'])
    ideal,hits=deltas.most_common(1)[0]
    last_delta=needed[last]
    main=[k for k in shared if not k.startswith(('DIST.data/','DIST.dist-info/')) and k!=first]
    main_counts=Counter(needed[k] for k in main)
    class_map=defaultdict(Counter)
    for k in shared:class_map[x[k]][y[k]]+=1
    target_counts=Counter(y[k] for k in shared)
    def eleven(stats,center):
        return min(wrong(stats,center+j) for j in range(-10,11,2))
    # Witness: the final path and a second path requiring a different shift.
    other=next((k for k in shared if needed[k]!=last_delta),'')
    k0=next((k for k in main if needed[k]!=last_delta),other)
    return dict(group=group,name=p,prev=a,to=b,matched=n,added=len(y)-n,removed=len(x)-n,
        nominal_shift_s=shift,nominal_miss=wrong(deltas,shift),nominal_11_miss=eleven(deltas,shift),
        last_only_miss=wrong(target_counts,x[last]+shift),last_only_11_miss=eleven(target_counts,x[last]+shift),
        true_last_shift_s=last_delta,true_last_shift_miss=wrong(deltas,last_delta),
        best_shift_s=ideal,best_shift_miss=n-hits,any_shift_ok=int(hits==n),
        shift_count=len(deltas),shift_histogram=json.dumps(sorted(deltas.items()),separators=(',',':')),
        witness_path=k0,witness_shift_s=needed.get(k0,''),
        body_n=len(main),body_11_miss=eleven(main_counts,shift),
        body_best_miss=len(main)-max(main_counts.values(),default=0),
        old_class_split_miss=n-sum(max(v.values()) for v in class_map.values()),
        old_upload=om['time'],new_upload=nm['time'],old_sha=om['sha'],new_sha=nm['sha'])
def run(groups):
    rows=[]
    for group in groups:
        for p,vs in read(DATA/(group+'.json')).items():
            for a,b in zip(vs,vs[1:]):
                row=compare(group,p,a,b);rows.append(row)
                print(group,b,*[row[k]for k in ('added','nominal_miss','nominal_11_miss','best_shift_miss','shift_count','body_11_miss','old_class_split_miss')],flush=True)
    for key in ('nominal_miss','nominal_11_miss','last_only_miss','last_only_11_miss','true_last_shift_miss','best_shift_miss','body_11_miss','body_best_miss','old_class_split_miss'):
        print(key,'zero-mismatch cases:',sum(row[key]==0 for row in rows),'of',len(rows))
    return rows
if __name__=='__main__':
    rows=run(sys.argv[1:] or GROUPS)
    if len(sys.argv)==1:
        buf=io.StringIO(newline='');w=csv.DictWriter(buf,rows[0]);w.writeheader();w.writerows(rows)
        Path(__file__).with_name('zero.csv').write_bytes(buf.getvalue().encode('utf-8-sig'))
