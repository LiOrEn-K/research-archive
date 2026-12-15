"""Cross-validate saved event coordinates and performance using only the Python standard library."""
import csv,sys,json,statistics
from hashlib import sha256
from pathlib import Path
from struct import pack
from collections import defaultdict
def rows(file):
    with file.open(encoding='utf8',newline='') as inp:return list(csv.DictReader(inp))
def stats(dirs):
    read=lambda name:[a for d in dirs for a in rows(d/(name+'.csv'))]
    depths=('16','20','24');ans={}
    def add(A,k):return sum(int(a[k]) for a in A)
    def need(b):
        if not b:raise ArithmeticError('cross-check')
    core=read('census');E=read('events')
    for m in ('pair','packed','bands','four'):
        R=[a for a in core if a['method']==m]
        ensure=[int(a['events'])==int(a['moments_ok'])==int(a['state_ok'])==int(a['tail_ok']) and a['tail_changes']=='0' for a in R]
        need(all(ensure))
        stats={k:add([x for x in R if x['depth']=='16'],k) for k in ('events','n4','n5','n6','n7','any_outside_pcm_events','outside_mask','any_above_half','any_above_40','any_plain_tail_events')}
        stats.update(sse=[add([x for x in R if x['depth']==b],'sse') for b in depths],changes=add(R,'changes'))
        ans[m]=stats
    files={x['file']:x for x in E}
    ans['intervals']=[add(E,k) for k in ('short_eligible','exact_eligible','long_eligible')]
    ans['files']=len(files);ans['filter_clips']=add(E,'clips')
    census={(a['file'],a['depth']):a for a in core if a['method']=='four'}
    n=ans['four']['events'];need(n==ans['intervals'][1])
    for method in ('word','pcm','rapid','unlocked','safe'):
        R=read(method+'_all')
        need(len(R)==n);F=defaultdict(list)
        bad=wins=loses=totless=0;perfile=[];windows=0
        for a in R:
            F[a['file']].append(a)
            z=[int(a['sse'+b])-int(a['base'+b]) for b in depths]
            bad+=int(max(z)>0);wins+=int(sum(z)<0);loses+=int(sum(z)>0);totless+=int(min(z)<0)
            for b in depths:
                need(int(a['post'+b])==0 and 5*int(a['peak'+b])<=2*((1<<(40-int(b)))-1))
        for f,z in F.items():
            q=sha256(b''.join(pack('<II',int(a['start']),int(a['start'])+int(a['n'])) for a in z)).hexdigest()
            windows+=sum(int(b['start'])-int(a['start'])<48000 for a,b in zip(z,z[1:]))
            for b in depths:
                base=census[f,b];need(q==base['intervals_sha'] and len(z)==int(base['events']) and add(z,'base'+b)==int(base['sse']))
            tot=lambda tag:sum(add(z,tag+b) for b in depths)
            perfile.append((tot('base')-tot('sse'))/tot('base') if tot('base') else 0)
        if method=='safe':need(bad==0)
        ans[method]=dict(sse=[add(R,'sse'+b) for b in depths],changes=sum(add(R,'changes'+b) for b in depths),
            worst=max(int(a['worst'+b]) for a in R for b in depths),
            any_depth_worse=bad,better=wins,worse=loses,same=n-wins-loses,tighter=totless,
            file_better=sum(v>0 for v in perfile),median_file=statistics.median(perfile),
            range_file=[min(perfile),max(perfile)],adjacent_within_1s=windows)
    T=read('compat');ans['ffmpeg']={}
    for k in sorted(set(a['method'] for a in T)):
        t=[a for a in T if a['method']==k]
        ans['ffmpeg'][k]=[sum(int(a[z])>0 for a in t) for z in ('patch_changed','post1s','post_changed','final_second')]
    G=[a for a in read('gain') if a['gain']=='57345' and a['kind'] in ('single','double')]
    ans['short1or2']=[add(G,'n'),add(G,'impossible')]
    n0=read('new')
    z=[a for a in n0 if a['method']=='four']
    need(all(a['tail_changes']=='0' and a['old_end']==a['end_state'] for a in z))
    ans['compressor']=[len(z)//3,len([a for a in n0 if a['status']=='no_edit']),sum(int(a['from_zero']) for a in z)//3]
    return ans
def collect(d):
    dirs=[d,d/'唱片',d/'终验']
    res={k:stats(ds) for k,ds in [('all',dirs),('C',dirs[:1]),('D',dirs[1:2]),('E',dirs[-1:])]}
    z=rows(d/'cycles.csv')
    res['blocks']={k:sum(int(a[k]) for a in z) for k in ('N','base','relaxed','local','cycle','safe','harmed','greedy_missing','safe_improved','safe_missing','safe_harmed')}
    res['blocks'].update(n=len(z),collision_blocks=sum(int(a['greedy_missing'])>0 for a in z),wins=sum(int(a['cycle'])>int(a['safe']) for a in z))
    return res
if __name__=='__main__':
    print(json.dumps(collect(Path(__file__).resolve().parent.parent/'数据'),ensure_ascii=False,indent=2))
