"""Small finite exhaustive tests and exact field-translation equivalence. No data files."""
from core import *
from itertools import product
from random import Random
import json
def demand(ok):
    if not ok:raise ArithmeticError
def field(r,s,slots,words):
    z=dict(words);k=0
    while k<len(slots):
        j=k+1
        while j<len(slots) and slots[j]==slots[k]:j+=1
        a,b=slots[k];m=1<<(j-k);u=1<<k
        e=((s//u-a*(r//u))*pow(b-a,-1,m))%m
        for i,delta in ((a,(r//u-e)%m),(b,e)):
            d=(((z[i]//u+delta)%m)-(z[i]//u)%m)*u
            z[i]+=d;r-=d;s-=d*i
        k=j
    demand(r%(1<<k)==s%(1<<k)==0)
    return z
def small():
    # w=2. Four positions with two bits each.
    slots=layout(4,(2,))
    for r,s in product(range(4),repeat=2):
        outputs=set()
        for tape in product(range(4),repeat=4):
            a=dict(enumerate(tape));_,z=transform(r,s,slots,a)
            demand(z==field(r,s,slots,a))
            demand(transform(r,s,slots,z,True)[1]==a)
            d=[z[i]-tape[i] for i in range(4)]
            demand((sum(d)-r)%4==0 and (sum(i*t for i,t in enumerate(d))-s)%4==0 and max(map(abs,d))<=2)
            outputs.add(tuple(z.values()))
        demand(len(outputs)==256)
    return 4096
def conflict():
    # Exhaust all schedules over 3 even and 3 odd positions for w=2,3,4;
    # only one ordered odd/even pair per bit. Construct offending target.
    hits=0
    for choice in product(range(9),repeat=4):
        pairs=[(2*(v//3),2*(v%3)+1) for v in choice]
        w,k,f=next((w,k,p) for w in (2,3,4) for k in range(w-1) for p in pairs[w-1] if p in pairs[k])
        t=(1<<(w-1))+(1<<k)
        _,z=transform(t,f*t,pairs,{i:0 for i in range(6)})
        demand(z[f]%(1<<w)>1<<(w-1))
        hits+=1
    return hits
def big():
    rng=Random(1215)
    for _ in range(4096):
        n=rng.randint(8,6000)
        slots=layout(n);a={i:rng.randrange(S) for i in range(n-8,n)}
        r=rng.randrange(-S,S);s=rng.randrange(-S,S)
        _,z=transform(r,s,slots,a)
        demand(z==field(r,s,slots,a) and transform(r,s,slots,z,True)[1]==a)
        for w in WIDTHS:
            q=1<<w;ds={i:z[i]%q-a[i]%q for i in a}
            demand(max(map(abs,ds.values()))<=q//2)
            demand((sum(ds.values())-r)%q==0 and (sum(k*v for k,v in ds.items())-s)%q==0)
    return 4096
def boundaries():
    rng=Random(600)
    counts=0
    for n in (8,9,11,23,48,143,513):
        for j in range(8):
            x=[(rng.choice((-32768,0,32767)),rng.randint(-32768,32767)) for _ in range(n)]
            old=[rng.randint(0,15*S//16) for _ in x]
            target=[rng.randint(0,15*S//16) for _ in x]
            p=schedule(x,old,target,j)
            for b in DEPTHS:
                half=1<<(39-b)
                init=[-half,half-1,half-1,-half]
                demand(render(x,old,b,j,st=init)[1]==render(x,target,b,j,p,init)[1])
                counts+=1
    for x,g,h in [([(1,2)]*7,[0]*7,[0]*7),([(1,2)]*8,[0]*8,[S]*8),([(32768,0)]*8,[0]*8,[0]*8)]:
        try:schedule(x,g,h)
        except ValueError:continue
        raise ArithmeticError("invalid parameters accepted")
    return counts
if __name__=='__main__':
    print(json.dumps(dict(exhaust_tapes_targets=small(),six_frame_conflicts=conflict(),nested_random=big(),
         state_extremes=boundaries(),reject=3)))