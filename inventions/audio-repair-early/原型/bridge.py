"""Integer stereo gain bridge. No external module required to load and apply a bank."""
from hashlib import sha256
from struct import pack
S=1<<24
G0=S*7//8

def center(x,m):
    return (x+m//2)%m-m//2

def coords(v,h):
    out=[]
    for j in range(len(v)):
        a,b=divmod(v[j]-sum(out[k]*h[k][j] for k in range(j)), h[j][j])
        if b: return None
        out.append(a)
    return out

def table(x):
    from operator import index
    return [[index(l),i*index(l),index(r),i*index(r)] for i,(l,r) in enumerate(x)]

def identity(a):
    return sha256(b''.join(pack('<ii',v[0],v[2]) for v in a)).hexdigest()

def dotrow(a,b):
    return [sum(k*v for k,v in zip(a,t)) for t in zip(*b)]

def roundtrip(a,r,b):
    """r: required residue, row vector. Integer operations, including for negative numbers."""
    q=b['q']; j=b['j']; m=len(j)
    c=coords([int(k)%q for k in r],b['h'])
    if c is None: raise ValueError("residue outside bank")
    wanted=list(r)
    d=[center(t,q) for t in dotrow(c,b['u'])]
    for k in range(m-1,-1,-1):
        r=b['basis'][k]; w=b['orth'][k]
        numer=sum(x*y for x,y in zip(d,w));denom=sum(x*y for x,y in zip(r,w))
        multiple=(2*numer+denom)//(2*denom)
        d=[z-multiple*x for z,x in zip(d,r)]
    if any(abs(t)>b['bound'][k] for k,t in enumerate(d)): raise ValueError("bound")
    if any((u-v)%q for u,v in zip(dotrow(d,[groupvec(a,g) for g in j]),wanted)): raise ValueError("moment")
    return d

def control(a,b,old,new,limit=64,guard=16):
    if b['q']!=S or guard<0 or limit<0: raise ValueError("wrong modulus or budget")
    validtable(a)
    if any(type(u) is not int for g in b['j'] for pair in g for u in pair):raise ValueError('group')
    n=len(a);j=b['j']
    active=[i for g in j for i,_ in g]
    if not (len(old)==len(new)==n and identity(a)==b['digest'] and
            len(active)==len(set(active)) and all(guard<=i<n-guard and abs(sign)==1 for g in j for i,sign in g)
            and len(b['bound'])==len(j) and max(b['bound'])<=limit):
        raise ValueError("source or configuration")
    if not all(type(t) is int and 0<=t<=S*15//16 for g in (old,new) for t in g):
        raise ValueError("gain domain")
    if any(not u<=new[i]<=S*15//16-u for g,u in zip(j,b['bound']) for i,_ in g):
        raise ValueError("insufficient gain margin")
    r=dotrow([o-t for o,t in zip(old,new)],a)
    d=roundtrip(a,r,b)
    out=list(new)
    for g,t in zip(j,d):
        for i,sign in g: out[i]+=sign*t
    if any(type(v) is not int for v in out+d):raise ValueError('integer')
    if max(map(abs,d),default=0)>limit or any(t<0 or t>S*15//16 for t in out):
        raise ValueError("range check")
    if any(t%S for t in dotrow([u-v for u,v in zip(old,out)],a)):
        raise ValueError("postcondition")
    return out,d

def validtable(a):
    if not a or any(len(z)!=4 or any(type(y) is not int for y in z)
        or z[1]!=i*z[0] or z[3]!=i*z[2] or
        min(z[0],z[2])< -32768 or max(z[0],z[2])>32767 for i,z in enumerate(a)):
        raise ValueError("not 16-bit stereo moments")

def validate(a,b,limit=64,guard=16):
    """Independent exact check, including for reloaded banks; no FLINT needed."""
    validtable(a)
    def integers(z):
        return (all(integers(v) for v in z) if isinstance(z,(list,tuple)) else type(z) is int)
    def chk(ok):
        if not ok:raise ValueError("invalid bank certificate")
    chk(all(integers(b[key]) for key in ('q','j','h','u','basis','orth','bound')))
    j=b['j'];m=len(j);q=b['q'];h=b['h'];u=b['u'];B=b['basis'];W=b['orth']
    chk(q==S and m>0 and guard>=0 and limit>0 and b['digest']==identity(a))
    used=[i for g in j for i,s in g]
    chk(len(used)==len(set(used)) and all(guard<=i<len(a)-guard and abs(s)==1 for g in j for i,s in g))
    chk(len(h)==len(u)==4 and len(b['bound'])==len(B)==len(W)==m and
        all(len(r)==m for r in B+W+u) and all(len(r)==4 for r in h))
    chk(all(h[i][i]>0 and all(v==0 for v in h[i][:i]) for i in range(4)))
    chk(all(coords(r,h) is not None for r in a+diagonal(q,4)))
    V=[groupvec(a,g) for g in j]
    for z,r in zip(u+B,h+[[0]*4]*m):
        chk(all((x-y)%q==0 for x,y in zip(dotrow(z,V),r)))
    unit=1<<40; sums=[0]*m
    for k,w in enumerate(W):
        for r in W[:k]+B[:k]:chk(sum(x*y for x,y in zip(w,r))==0)
        length=sum(x*x for x in w)
        num=sum(x*y for x,y in zip(w,B[k]))
        chk(num>0)
        sums=[s+(unit*abs(x)*num+length-1)//length for s,x in zip(sums,w)]
    chk([v//(2*unit) for v in sums]==b['bound'] and max(b['bound'])<=limit)
    return True


def choose(n,m,guard):
    if m>n-guard*2: raise ValueError("short window")
    return [guard+i*(n-guard*2)//m for i in range(m)]

def group(a,size,guard,mode):
    idx=list(range(guard,len(a)-guard))
    if mode=='point': return [[(i,1)] for i in choose(len(a),size,guard)]
    out=[[] for _ in range(size)]
    # consecutive support zones. alternate direction of stereo gain modulation
    f=sum(abs(a[i][0]+a[i][2]) for i in idx)
    s=sum(abs(a[i][0]-a[i][2]) for i in idx)
    m=size//2
    for h in range(m):
        lo=h*len(idx)//m; hi=(h+1)*len(idx)//m
        part=idx[lo:hi]
        if mode=='balance':
            # pivot: highest normalized excess of sum over difference; reserve at least one per direction
            rank=sorted(part,key=lambda i: abs(a[i][0]+a[i][2])*s-abs(a[i][0]-a[i][2])*f,reverse=True)
            n=max(1,min(len(part)-1,(len(part)*s+(s+f)//2)//max(1,s+f)))
            plus=set(rank[:n])
        for k,i in enumerate(part):
            g=int(i not in plus) if mode=='balance' else k%2
            w=a[i][0]+(1-2*g)*a[i][2]
            if mode=='plain': w=1
            if mode=='mid': w=a[i][0]+a[i][2]
            if mode=='side': w=a[i][0]-a[i][2]
            out[2*h+g].append((i,1 if w>=0 else -1))
    return out

def groupvec(a,group):
    return [sum(t*a[i][k] for i,t in group) for k in range(4)]

def rows(t): return [list(map(int,u)) for u in t.tolist()]

def compilegroup(a,j,q,h):
    from flint import fmpz_mat as mat
    m=len(j)
    M=mat([groupvec(a,g) for g in j]+diagonal(q,4))
    H,T=M.hnf(transform=True)
    if rows(H)[:4]!=h or T*M!=H:raise ArithmeticError("HNF")
    U=[r[:m] for r in rows(T)]
    B=mat(U[4:]).lll(delta=0.91)
    basis=rows(B)
    # Exact Gram-Schmidt by fraction-free elimination on [B B^T | B].
    aug=mat([z+r for z,r in zip(rows(B*B.transpose()),basis)])
    perm,_,_,tri=aug.fflu()
    if rows(perm)!=diagonal(1,m):raise ArithmeticError("pivot")
    terms=rows(tri)
    orth=[z[m:] for z in terms]
    den=[1]+[terms[k][k] for k in range(m-1)]
    if any(d<=0 for d in den):raise ArithmeticError("singular")
    if mat(orth)*B.transpose()!=mat([z[:m] for z in terms]):raise ArithmeticError("orthogonality")
    unit=1<<40
    ub=[sum((unit*abs(x)+d-1)//d for x,d in zip(col,den))//(2*unit) for col in zip(*orth)]
    u=[[center(x,q) for x in r] for r in U[:4]]
    return dict(q=q,j=j,h=h,basis=basis,u=u,orth=orth,bound=ub,digest=identity(a)),u,B

def diagonal(q,d):
    return [[q*int(i==k) for k in range(d)] for i in range(d)]

def lifted(a,h):
    if h==diagonal(1,4):return a
    return [coords(v,h) for v in a]

def weak(a,b,U,B):
    # A character of the actual finite image, not assumed to be the full group.
    from flint import fmpz_mat as mat
    q=b['q']; m=len(b['j'])
    C=mat(rows(B.inv()*q))
    if C*B!=mat(diagonal(q,m)):raise ArithmeticError("inverse")
    options=[]
    for v in rows(C.transpose().lll(delta=0.91)):
        vs=[center(t,q) for t in v]
        if any(vs):options.append((sum(map(abs,vs)),vs))
    if not options:return None
    cost,v=min(options)
    phi=[center(sum(x*y for x,y in zip(r,v)),q) for r in U]
    charges=[center(sum(x*y for x,y in zip(r,phi)),q) for r in lifted(a,b['h'])]
    if [center(sum(charges[i]*s for i,s in g),q) for g in b['j']]!=v:raise ArithmeticError("dual")
    return cost,phi,charges

def reroute(b,weakness,limit):
    # change only signs on disjoint fixed groups; retain all generator classes mod 2 I
    q=b['q']; j=b['j'][:]
    cost,phi,charges=weakness
    options=[]
    for k,g in enumerate(j):
        x=abs(center(sum(charges[i]*s for i,s in g),q))
        y=abs(center(sum(abs(charges[i]) for i,s in g),q))
        if y>x:options.append((y-x,k))
    goal=(q//2+limit-1)//limit
    for gain,k in sorted(options,reverse=True):
        j[k]=[(i,1 if charges[i]>=0 else -1) for i,s in j[k]]
        cost+=gain
        if cost>=goal*4:break
    return j,cost

def regroup(a,b,w,pack=True):
    # Equivalent generator classes: remove pairs with equal class in I/2I,
    # never require original sample values to be odd.
    q=b['q'];m=len(b['j'])
    v=lifted(a,b['h']); charges=w[2]
    out=[[] for g in b['j']]
    packets=[]
    for k,g in enumerate(b['j']):
        pending={}
        for i,_ in g:
            color=tuple(u%2 for u in v[i])
            if not pack:packets.append((i,))
            elif color in pending:packets.append((i,pending.pop(color)))
            elif not any(color):packets.append((i,))
            else:pending[color]=i
        out[k]=list(pending.values())
    # select the most independent second channel from either L or R
    ids=[i for g in b['j'] for i,_ in g]
    f=sum(abs(charges[i]) for i in ids)
    if not f:return b['j']
    # remove correlated part from companion direction
    sq=sum(charges[i]**2 for i in ids)
    def alt(h):
        t=sum(a[i][h]*charges[i] for i in ids)
        return [r[h]-((t*c+sq//2)//sq) for r,c in zip(a,charges)]
    other=max([alt(0),alt(2)],key=lambda ar:sum(abs(ar[i]) for i in ids))
    s=sum(abs(other[i]) for i in ids)
    n=min(m,max(1,(m*s+ (f+s)//2)//(f+s))) if s else m
    if n==m and s:n-=1
    # choose controls with large unpaired weight in the weak direction
    def weight(g,x):return sum(abs(x[i]) for i in g)
    weakset=set(sorted(range(m),key=lambda k:weight(out[k],charges)*s-weight(out[k],other)*f,reverse=True)[:n])
    def axis(k):return charges if k in weakset else other
    loads=[weight(g,axis(k)) for k,g in enumerate(out)]
    A=[k for k in range(m) if k in weakset]
    B=[k for k in range(m) if k not in weakset]
    # equalize the useful projection through even transfers
    packets.sort(key=lambda g:max(weight(g,charges),weight(g,other)),reverse=True)
    totals=[sum(loads[k] for k in kk) for kk in (A,B)]
    for g in packets:
        c=weight(g,charges);d=weight(g,other)
        takeA=not B or c*(1+totals[1])**2 >= d*(1+totals[0])**2
        k=min(A if takeA else B,key=lambda k:loads[k])
        out[k].extend(g)
        z=c if takeA else d
        totals[0 if takeA else 1]+=z
        loads[k]+=z
    return [[(i,1 if axis(k)[i]>=0 else -1) for i in g] for k,g in enumerate(out)]


def build(a,q=1<<24,limit=64,guard=16,sizes=(40,),repair=True,mode='plain',steps=3,allow=False,route='packet'):
    from flint import fmpz_mat as mat
    validtable(a)
    if steps<0 or not a or q<2 or q&(q-1) or limit<1 or guard<0: raise ValueError("configuration")
    diag=diagonal(q,4)
    hist=[];best=None
    for size in sizes:
        if size<2 or size+2*guard>len(a) or size%2:continue
        j=group(a,size,guard,mode)
        while True:
            M=mat([groupvec(a,g) for g in j]+diag)
            h=rows(M.hnf())[:4]
            bad=next((i for i,v in enumerate(a) if coords(v,h) is None),None) if h!=diagonal(1,4) else None
            if bad is None: break
            if not repair:
                hist.append(dict(miss=bad));break
            extra=next((i for i in range(guard,len(a)-guard) if coords(a[i],h) is None),None)
            if extra is None:raise ValueError("protected generators necessary")
            hist.append(dict(split=extra))
            for g in j:
                for t in (1,-1):
                    if (extra,t) in g:g.remove((extra,t))
            j.append([(extra,1)])
        if bad is not None:continue
        for step in range(steps+1):
            b,U,B=compilegroup(a,j,q,h)
            upper=max(b['bound'])
            rec=dict(m=len(j),bound=upper)
            hist.append(rec)
            if best is None or upper<max(best['bound']):best=b
            if upper<=limit:
                b['history']=hist
                return b
            w=weak(a,b,U,B)
            if w is None:break
            cost,phi,charges=w
            if route=='sign':j,_=reroute(b,w,limit)
            elif route=='free':j=regroup(a,b,w,False)
            elif route=='packet':j=regroup(a,b,w)
            else:raise ValueError("route")
            labels=lifted(a,h)
            same=all(all((r-s)%2==0 for r,s in zip(groupvec(labels,g),groupvec(labels,hg)))
                     for g,hg in zip(j,b['j']))
            if not same and route!='free':raise ArithmeticError("class")
            if not same and rows(mat([groupvec(a,g) for g in j]+diag).hnf())[:4]!=h:
                rec.update(lost=True)
                break
            after=sum(abs(center(sum(charges[i]*s for i,s in g),q)) for g in j)
            rec.update(cost=cost,phi=phi,after=after,same=same)
            if after<=cost:break
    if allow and best is not None:
        best['history']=hist
        return best
    raise ValueError(("no bank",hist))


def edit(n,k):
    # scripted level cuts with ramps, including an irregular shape
    if k not in range(3):raise ValueError('choose 0, 1 or 2')
    depth=(S//5+7,S//2-31,S//3+29)[k]
    edge=(n//6,n//2,n//12)[k]
    return [G0-depth*min(i,n-1-i,edge)//edge+(i*i%8131 if k==2 and 0<i<n-1 else 0)
            for i in range(n)]