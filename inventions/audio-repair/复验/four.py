"""R8.2. No external package. Canonical 16-ary residue-fiber bijections."""
from functools import lru_cache
from operator import index
from hashlib import sha256
from pathlib import Path
from core import digit,S,WIDTHS
BASE=16
D=6
ALL=(1<<256)-1
def point(g,i):
    z,w=divmod(i,16)
    return ((g//16+z+2*w)%16,(g%16-2*z-3*w)%16,z,w)
def group(v):
    x,y,z,w=v
    return 16*((x-z-2*w)%16)+(y+2*z+3*w)%16
V=[[point(g,i) for i in range(256)] for g in range(256)]
@lru_cache(256)
def bands(h):
    ans=[]
    for j in range(4):
        single=[0]*16
        for i,p in enumerate(V[h]):single[p[j]]|=1<<i
        ans.append([sum(single[max(0,b-D):b+D+1]) for b in range(16)])
    return ans
def graph(g,h):
    a,b,c,d=bands(h)
    return [a[x]&b[y]&c[z]&d[w] for x,y,z,w in V[g]]
def match(g,h):
    """Rows in ascending order, first unused neighbor; else BFS augmentation."""
    if g==h:return bytes(range(256))
    edges=graph(g,h)
    spare=ALL;out=[-1]*256;own=[-1]*256
    for i,e in enumerate(edges):
        easy=e&spare
        if easy:
            j=(easy&-easy).bit_length()-1
            spare^=1<<j;out[i]=j;own[j]=i
            continue
        queue=[i]; unseen=ALL;prev=[-1]*256
        for row in queue:
            opts=edges[row]&unseen
            if opts&spare:
                z=opts&spare;j=(z&-z).bit_length()-1
                spare^=1<<j;prev[j]=row
                while j!=-1:
                    k=prev[j];own[j]=k;out[k],j=j,out[k]
                break
            unseen^=opts
            while opts:
                bit=opts&-opts;opts^=bit
                pos=bit.bit_length()-1;prev[pos]=row;queue.append(own[pos])
        else:raise ArithmeticError(('Hall obstruction',g,h,i))
    return bytes(out)
def inv(row):
    z=bytearray(256)
    for i,j in enumerate(row):z[j]=i
    return bytes(z)
CERT=None
CERT_SHA='82d7ed694cfb7224018ca66df90b32a42a8c0c4660df003d942ce5dc1081d554'
def load_cert(path):
    global CERT
    data=Path(path).read_bytes()
    if len(data)!=8355840 or sha256(data).hexdigest()!=CERT_SHA:raise ValueError('certificate integrity')
    CERT=data;table.cache_clear()
@lru_cache(1024)
def table(g,h):
    if g>h:return inv(table(h,g))
    if g==h or CERT is None:return match(g,h)
    off=256*(g*(511-g)//2+h-g-1)
    return CERT[off:off+256]
def transfer(a,r,t,reverse=False,greedy=False):
    """t relative to first of the four tail frames; reverse reads new words."""
    if reverse and greedy:raise ValueError('noninvertible control')
    a=tuple(map(index,a));r=index(r);t=index(t)
    if len(a)!=4 or any(not 0<=v<S for v in a):raise ValueError('words')
    out=[0]*4
    sign=-1 if reverse else 1
    for k in range(0,24,4):
        b=[(v>>k)&15 for v in a]
        g=group(b)
        h=16*((g//16+sign*(r-t))%16)+(g%16+sign*t)%16
        i=16*b[2]+b[3]
        if greedy:
            j=min((j for j,p in enumerate(V[h]) if all(abs(x-y)<=D for x,y in zip(b,p))),
                  key=lambda j:sum((x-y)**2 for x,y in zip(b,V[h][j])))
        else:j=table(g,h)[i]
        p=V[h][j]
        for l in range(4):
            d=sign*(p[l]-b[l])
            if abs(d)>D:raise ArithmeticError('digit bound')
            r-=d;t-=l*d;out[l]|=p[l]<<k
        if r%16 or t%16:raise ArithmeticError('residues')
        r//=16;t//=16
    return tuple(out)
def residuals(old,ordinary):
    """16-bit output has 24 retained bits. No dependence on mask or A words
    if both passes have identical prefix, timebase and noise generators."""
    if len(old)!=4 or len(ordinary)!=4:raise ValueError('stereo state')
    if any(not -S//2<=index(v)<S//2 for v in (*old,*ordinary)):raise ValueError('state range')
    for c in (0,2):
        e=index(old[c])-index(ordinary[c])
        f=index(old[c+1])-index(ordinary[c+1])
        yield (e-f)%S,(3*(e-f)-f)%S
def plan4(n,origin,old,ordinary,greedy=False):
    n=index(n);origin=index(origin)
    if n<4 or origin<0:raise ValueError('support')
    plan={}
    for c,(r,t) in enumerate(residuals(old,ordinary)):
        a=tuple(digit(origin,i,c) for i in range(n-4,n))
        b=transfer(a,r,t,greedy=greedy)
        for j,(v,w) in enumerate(zip(a,b)):
            if v!=w:plan[2*(n-4+j)+c]=v^w
    return plan
