"""Two real repair windows without distributing a full recording. Stdlib only."""
import json,struct
from pathlib import Path
from core import digit,word,S,DEPTHS,sha256
from four import load_cert,residuals,plan4
from portable import guarded
from drift import advance,shifted,next_delta
def need(t):
    if not t:raise ArithmeticError('演算结果不一致')
def render(x,o,k,st,g,p=None):
    q=1<<(40-k);e=list(st);out=[]
    for i,v in enumerate(x):
        row=[]
        for c in (0,1):
            j=2*c
            a=digit(o,i,c)^(p or {}).get(2*i+c,0)
            z=v[c]*g+a%q-word(4*(o+i)+j+1)%q+2*e[j]-e[j+1]
            y=(z+q//2)//q
            e[j+1],e[j]=e[j],z-q*y;row.append(y)
        out.append(row)
    return out,e
def metrics(samples,ref):
    ret=[]
    for k in DEPTHS:
        for c in (0,1):
            d=[abs(x[c]-y[c]) for x,y in zip(samples[k],ref[k])]
            ret.append([sum(v*v for v in d),max(d),sum(v>0 for v in d)])
    return ret
def test(verbose=True):
    root=Path(__file__).parent;load_cert(root/'pairs.bin')
    obj=json.loads((root/'two.json').read_text('utf8'));g=obj['g'];first,case=obj['events']
    start=first['a'];end=start+len(first['before']);a=case['a']
    original,plain=(render(first[k],start,16,first['state']['16'],g)[1] for k in ['before','after'])
    delta=next_delta([0]*4,end-start,plain,original)
    entry={int(k):v for k,v in case['state'].items()}
    other=shifted(entry,advance(delta,a-end))
    if verbose:print('首窗末差',delta,'跨越',a-end,'帧，第二窗16位整轨参照入口',other[16])
    x=case['after']
    old={};normal={};local={};stream={}
    for k in DEPTHS:
        _,old[k]=render(case['before'],a,k,entry[k],g)
        local[k],normal[k]=render(x,a,k,entry[k],g)
        stream[k],_=render(x,a,k,other[k],g)
    results={}
    for name in ('固定四帧','只保护局部','同时保护两个参照'):
        if name=='固定四帧':p=plan4(4,a,old[16],normal[16])
        else:
            p={}
            for c,(r,t) in enumerate(residuals(old[16],normal[16])):
                src=tuple(digit(a,i,c) for i in range(4));other_word=[word(4*(a+i)+2*c+1)%S for i in range(4)]
                def channel(E):return [E[k][2*c:2*c+2] for k in (24,20,16)]
                alt=channel(other) if name.startswith('同时') else None
                y=guarded(src,other_word,[v[c]*g for v in x],channel(entry),r,t,other=alt)
                for i,(b,d) in enumerate(zip(src,y)):p[2*i+c]=b^d
        out={}
        for k in DEPTHS:
            out[k],z=render(x,a,k,entry[k],g,p);need(z==old[k])
        scores=[metrics(out,t) for t in (local,stream)]
        sums=[sum(item[0] for item in v) for v in scores]
        digest=sha256(struct.pack('<8I',*(p.get(i,0) for i in range(8)))).hexdigest()
        results[name]=dict(sums=sums,metrics=scores,mask=digest)
        if verbose:print(name,'第二窗码差平方和：同入口',sums[0],'连续普通导出',sums[1])
    need([r['sums'] for r in results.values()]==[[30,21],[27,22],[28,17]])
    fixed,_,dual=list(results.values())
    need(dual['mask']=='50ff422861bbcf0973c0b205c26c1aa198785f21addef8d30a9571776cf0706a')
    for f,d in zip(fixed['metrics'],dual['metrics']):
        need(all(v<=w for row,lim in zip(d,f) for v,w in zip(row,lim)))
    return results
if __name__=='__main__':test()
