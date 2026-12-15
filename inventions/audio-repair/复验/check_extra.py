"""Cross-check the two speed runs, ablations and gap moments; no external packages."""
from pathlib import Path
import csv,statistics as st
from collections import Counter,defaultdict
D=Path(__file__).resolve().parent.parent/'数据'
def load(path):
    with path.open(encoding='utf-8-sig',newline='') as f:yield from csv.DictReader(f)
def need(v,k):
    if not v:raise ArithmeticError(k)
def ident(z):return z['file'],int(z['start']),int(z['n'])
def median(v):return st.median(v)/1e6
def main():
    coords={};byfile=defaultdict(list)
    for sub in (D,D/'标测'):
        for r in load(sub/'dual.csv'):
            key=ident(r);need(key not in coords,key)
            coords[key]=(r['mask_sha'],int(r['fixed_local_sse']),int(r['fixed_stream_sse']))
            byfile[key[0]].append(key)
    need(len(coords)==33928 and len(byfile)==110,'population')
    direct={r['file']:r for r in load(D/'direct.csv')};need(set(direct)==set(byfile),'direct')
    for k,items in byfile.items():
        r=direct[k]
        need(int(r['events'])==len(items) and int(r['states_equal'])==9*len(items)
             and int(r['frames_changed'])==sum(a[2] for a in items),k)
    print('moments',len(coords)*9,'state comparisons')
    sums=Counter();keys=[]
    for z in load(D/'mixed.csv'):
        k=ident(z);keys.append(k)
        need(tuple(int(z['fixed_'+name+'_sse']) for name in ('local','stream'))==coords[k][1:],k)
        for key,val in z.items():
            if key.endswith(('_sse','_bad','assignment')):
                x=int(val);need(x>=0 and (key.endswith('_sse') or x<=1),k)
                sums[key]+=x
    need(list(coords)==keys,'ablation order')
    print('ablations',dict(sums))
    for part in (D,D/'重编译'):
        fast=[];overlap=[];full=[];keys=[]
        for z in load(part/'fast.csv'):
            k=ident(z);keys.append(k)
            need(coords[k][0]==z['mask_sha'],k)
            v=[int(z[q+'_ns']) for q in ('first','second','third')]
            need(min(v)>0 and st.median(v)==int(z['fast_ns']),k)
            fast.append(int(z['fast_ns']))
            pair=byfile[k[0]]
            need(bool(z['full_ns'])==(k in (pair[0],pair[-1])),k)
            if z['full_ns']:overlap.append(fast[-1]);full.append(int(z['full_ns']))
        need(list(coords)==keys,'fast coverage')
        print(part.name,'fast ms',median(fast),'paired',len(full),median(full),'->',median(overlap))
        sparse=[];walk=[];seen=set()
        for z in load(part/'sparse.csv'):
            k=z['file'];pairs=byfile[k];f=pairs[0];b=pairs[-1]
            need(k not in seen and int(z['first_end'])==f[1]+f[2] and int(z['last_start'])==b[1]
                 and int(z['gap'])==b[1]-f[1]-f[2],k)
            seen.add(k)
            for name,arr in [('skip',sparse),('walk',walk)]:
                v=list(map(int,z[name+'_timings'].split(';')))
                need(len(v)==9 and min(v)>0 and st.median(v)==int(z[name+'_ns']),k)
                arr.append(st.median(v))
        need(seen=={k for k,items in byfile.items() if len(items)>1},'sparse coverage')
        print('sparse pairs',len(walk),'wins',sum(r<t for r,t in zip(sparse,walk)),'ms',median(walk),'->',median(sparse))
if __name__=='__main__':main()
