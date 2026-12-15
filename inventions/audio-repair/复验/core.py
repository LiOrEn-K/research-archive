"""R7: renderer's nested dither word transform. Python 3.10+, standard library."""
from operator import index
from struct import pack
from hashlib import sha256
S=1<<24
G0=7*S//8
DEPTHS=(16,20,24)
WIDTHS=(16,20,24)
MASK=(1<<64)-1
def word(z):
    v=(z+0x9E3779B97F4A7C15)&MASK
    v=((v^(v>>30))*0xBF58476D1CE4E5B9)&MASK
    v=((v^(v>>27))*0x94D049BB133111EB)&MASK
    return v^(v>>31)
def digit(origin,i,c):
    return word(4*(origin+i)+2*c)&(S-1)
def layout(n,ws=WIDTHS,kind='packed'):
    if not ws or tuple(sorted(set(ws)))!=tuple(ws) or min(ws)<1 or max(ws)>24:raise ValueError('widths')
    high=[w-1 for w in ws]
    if kind=='packed':labels=[high.index(k)+1 if k in high else 0 for k in range(max(ws))]
    elif kind=='spread':labels=list(range(max(ws)))
    elif kind=='pair':labels=[0]*max(ws)
    elif kind=='one_top':labels=[int(k in high) for k in range(max(ws))]
    else:raise ValueError('layout')
    size=2*(1+max(labels))
    if n<size:raise ValueError('short interval')
    return [(n-size+2*p,n-size+2*p+1) for p in labels]
def transform(r0,r1,slots,words,reverse=False):
    # Complete low planes first. reverse=True reads the transformed A tape.
    changed=dict(words); out={}
    for k,(i,j) in enumerate(slots):
        u=1<<k
        if not (j-i)&1 or r0%u or r1%u:raise ArithmeticError('noninvertible pair or carry')
        h=(r0//u)&1
        second=((r1//u)-i*h)&1
        for p,flip in ((i,h^second),(j,second)):
            if not flip:continue
            v=changed[p];new=v^u
            change=(v-new) if reverse else (new-v)
            r0-=change;r1-=p*change
            changed[p]=new;out[p]=out.get(p,0)^u
    q=1<<len(slots)
    if r0%q or r1%q:raise ArithmeticError('open residue')
    return out,changed

def schedule(x,old,target,origin=0,kind='packed',ws=WIDTHS,lookup=digit):
    if origin<0 or type(origin) is not int or len(x)!=len(old) or len(x)!=len(target):raise ValueError('context')
    n=len(x);slots=layout(n,ws,kind)
    if any(type(w) is not int for w in ws):raise ValueError("width type")
    q=1<<max(ws)
    r=[[0,0],[0,0]]
    for i,(pair,g,h) in enumerate(zip(x,old,target)):
        g=index(g);h=index(h)
        if len(pair)!=2 or not (0<=g<=15*S//16 and 0<=h<=15*S//16):raise ValueError('gain or input')
        for c,t in enumerate(pair):
            v=index(t)
            if v< -32768 or v>32767:raise ValueError('not PCM16')
            delta=v*(g-h)
            r[c][0]+=delta;r[c][1]+=i*delta
    plan={}
    for c in range(2):
        a={p:index(lookup(origin,p,c))&(q-1) for slot in set(slots) for p in slot}
        if kind=='pair':
            i,j=slots[0];s,t=r[c]
            z=t-i*s
            changes={i:s-z,j:z}
            out={p:a[p]^((a[p]+b)%q) for p,b in changes.items()}
        else:out,_=transform(*r[c],slots,a)
        for p,z in out.items():
            if z:plan[2*p+c]=z
        for w in ws:
            mod=1<<w
            err=[0,0]
            for p,z in out.items():
                d=((a[p]^z)%mod)-(a[p]%mod)
                if kind in ('packed','spread') and abs(d)>mod//2:raise ArithmeticError('peak')
                err[0]+=d;err[1]+=p*d
            if any((t-v)%mod for t,v in zip(r[c],err)):raise ArithmeticError('moments')
    return plan

def render(x,g,bits,origin,plan=None,st=(0,0,0,0)):
    if bits not in DEPTHS or len(x)!=len(g) or origin<0:raise ValueError('render configuration')
    origin=index(origin);bits=index(bits)
    e=list(map(index,st));q=1<<(40-bits);y=[];plan=plan or {}
    if len(e)!=4 or any(t< -q//2 or t>=q//2 for t in e):raise ValueError('state')
    if any(not (0<=index(k)<2*len(x) and 0<=index(v)<S) for k,v in plan.items()):raise ValueError('mask')
    for i,(pair,level) in enumerate(zip(x,g)):
        if len(pair)!=2 or not 0<=index(level)<=15*S//16:raise ValueError('gain or input')
        for c,sample in enumerate(pair):
            if not -32768<=index(sample)<=32767:raise ValueError("PCM16")
            k=4*(origin+i)+2*c
            noise=(word(k)^index(plan.get(2*i+c,0)))%q-word(k+1)%q
            u=index(sample)*index(level)+2*e[2*c]-e[2*c+1]+noise
            code=(u+q//2)//q
            if not -(1<<(bits-1))<=code<(1<<(bits-1)): raise OverflowError
            e[2*c+1]=e[2*c];e[2*c]=u-q*code
            y.append(code)
    return y,e

def digest(y):
    return sha256(pack('<%di'%len(y),*y)).hexdigest()
