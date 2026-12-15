"""Pure Python R10.2. This module requires no C library or scientific package."""
from drift import advance,shifted
from four import transfer,residuals,load_cert
from core import digit,word,S,DEPTHS,render
from pathlib import Path
MASK=0x333<<13
CUT=100000
def assign(cost):
    n=16
    u=[0]*17;v=u.copy();p=u.copy();prev=u.copy()
    for i in range(1,17):
        best=[4*CUT]*17;used=[False]*17
        j=0;p[0]=i
        while True:
            used[j]=True;row=p[j];d=4*CUT;k=0
            for a in range(1,17):
                if used[a]:continue
                z=cost[row-1][a-1]-u[row]-v[a]
                if z<best[a]:best[a]=z;prev[a]=j
                if best[a]<d or (best[a]==d and p[k] and not p[a]):d=best[a];k=a
            if not k or not 0<=d<CUT:raise ArithmeticError('unreachable')
            for a in range(17):
                if used[a]:u[p[a]]+=d;v[a]-=d
                else:best[a]-=d
            j=k
            if not p[j]:break
        while j:
            k=prev[j];p[j]=p[k];j=k
    result=[-1]*16
    for j,i in enumerate(p[1:],1):
        if i<1 or result[i-1]!=-1 or cost[i-1][j-1]>=CUT or cost[i-1][j-1]!=u[i]+v[j]:
            raise ArithmeticError('primal')
        if min(a-b for a,b in zip(cost[i-1],v[1:]))<u[i]:raise ArithmeticError('dual')
        result[i-1]=j-1
    return result
def rank(a):
    return sum((4*((a[2]>>(13+i))&3)+((a[3]>>(13+i))&3))<<i for i in (0,4,8))
def block(a):
    return [((a[0]-a[2]-2*a[3]+z+2*w)%S,(a[1]+2*a[2]+3*a[3]-2*z-3*w)%S,z,w)
         for i in range(4096)
         for z in [(a[2]&~MASK)+sum(((i>>(j+2))&3)<<(13+j) for j in (0,4,8))]
         for w in [(a[3]&~MASK)+sum(((i>>j)&3)<<(13+j) for j in (0,4,8))]]
def guarded(a,B,xg,state,r,t,reverse=False,trace=None,other=None):
    original=transfer(a,r,t,True) if reverse else a
    X=block(original);D=[transfer(x,r,t) for x in X]
    Q=[1<<k for k in (16,20,24)];P=list(range(4096))
    def render4(row,init=state):
        result=[]
        for h,q in enumerate(Q):
            e,f=init[h]
            codes=[]
            for l in range(4):
                u=xg[l]+row[l]%q-B[l]%q+2*e-f
                y=(u+q//2)//q
                f,e=e,u-q*y;codes.append(y)
            result.append(codes)
        return result
    A=list(map(render4,X));Z=list(map(render4,D))
    # Count both references in the fee even when identical; share their trajectories.
    V=None
    if other is not None:
        V=A if tuple(map(tuple,other))==tuple(map(tuple,state)) else [render4(row,other) for row in X]
    def compare(i,j):
        scores=[]
        for h,q in enumerate(Q):
            lim=2*(q-1)//5
            for p,w in zip(X[i],D[j]):
                if abs(p%q-w%q)>lim:return None
            for src in ([A,V] if V is not None else [A]):
                a,b,c,d=(abs(x-y) for x,y in zip(src[i][h],Z[j][h]))
                scores.extend((a*a+b*b+c*c+d*d,max(a,b,c,d),(a!=0)+(b!=0)+(c!=0)+(d!=0)))
        return scores
    budgets=[compare(i,i) for i in P]
    def price(i,j,tie):
        s=compare(i,j)
        if s is None or any(x>y for x,y in zip(s,budgets[i])):return CUT
        return 17*sum(s[::3])+tie
    for step in (1,16,256):
        for start in range(4096):
            if start&(step*15):continue
            rows=range(start,start+16*step,step)
            dest=[P[i] for i in rows]
            cost=[[price(i,j,q!=z) for z,j in enumerate(dest)] for q,i in enumerate(rows)]
            perm=assign(cost)
            for i,k in zip(rows,perm):P[i]=dest[k]
        if trace is not None:trace.append(P[rank(original)])
    if len(set(P))!=4096:raise ArithmeticError('permutation')
    j=rank(original)
    if X[j]!=original:raise ArithmeticError('rank')
    if reverse:return X[P.index(j)]
    return D[P[j]]
def local(x,levels,origin,entry,base,plain,trace=None,delta=None):
    n=len(x);p=origin+n-4
    if n<4 or origin<0:raise ValueError('window')
    states={}
    for depth in DEPTHS:
        _,states[depth]=render(x[:-4],levels[:-4],depth,origin,st=entry[depth])
    second=shifted(states,advance(delta,n-4)) if delta is not None else None
    mask={}
    for c,(r,t) in enumerate(residuals(base,plain)):
        a=tuple(digit(p,i,c) for i in range(4))
        B=[word(4*(p+i)+2*c+1)%S for i in range(4)]
        product=[int(row[c])*int(g) for row,g in zip(x[-4:],levels[-4:])]
        state=[states[b][2*c:2*c+2] for b in (24,20,16)]
        if r==t==0:continue
        extra=[second[b][2*c:2*c+2] for b in (24,20,16)] if second is not None else None
        d=guarded(a,B,product,state,r,t,trace=trace,other=extra)
        for i,(v,w) in enumerate(zip(a,d)):
            if v!=w:mask[2*(n-4+i)+c]=v^w
    return mask