"""R10: joint row-safe permutation. Baseline=R8.2, per-channel and per-depth.
Requires the exact pairs.bin and guard.cpp compiled with its rapid.cpp dependency.
"""
import ctypes as ct
from pathlib import Path
import four
from core import digit, S
from adapt import _I, _P, _U8, _context, _aux, _vec
from operator import index
from functools import lru_cache
@lru_cache(1)
def anchors():
    four.load_cert(Path(__file__).with_name('pairs.bin'))
    buf=b''.join(four.table(a,b) for a in range(256) for b in range(256))
    return (_U8*len(buf)).from_buffer_copy(buf)
def rank(v,mask):
    return sum(((v>>b)&1)<<i for i,b in enumerate(j for j in range(24) if mask&(1<<j)))
class Guard:
    def __init__(self,dll,mask=0x00f000,flags=3,limit=False):
        self.f=ct.CDLL(str(Path(dll).resolve())).guard4
        self.f.argtypes=[ct.c_int]*7+[_P]*3+[ct.POINTER(_U8),ct.c_int,ct.c_int,
            ct.POINTER(_U8),_P,_P,ct.POINTER(ct.c_int)]
        self.f.restype=ct.c_int
        self.mask=index(mask)
        if not 0<self.mask<S or self.mask.bit_count()!=4 or flags not in (0,1,3):raise ValueError('settings')
        self.flags=flags;self.limit=bool(limit);self.anchor=anchors()
    def transfer(self,a,r,t,c,context,reverse=False,certificate=False):
        origin,products,entries,mode=context
        if c not in (0,1):raise ValueError('channel')
        a=_vec(a,4,0,S);r=index(r)%S;t=index(t)%S
        x=four.transfer(a,r,t,True) if reverse else a
        p=self.mask;idx=16*rank(x[2],p)+rank(x[3],p)
        raw=(_I*4)(*_aux(origin,c));xg=(_I*4)(*(z[c] for z in products))
        entry=(_I*6)(*(v for b in (24,20,16) for v in entries[b][2*c:2*c+2]))
        s=sum(x)%S;z=(x[1]+2*x[2]+3*x[3])%S
        perm=(_U8*256)();out=(ct.c_int*1024)();u=(_I*256)();v=(_I*256)()
        err=self.f(p,r,t,s,z,x[2]&~p,x[3]&~p,raw,xg,entry,self.anchor,
                   self.limit,self.flags,perm,u,v,out)
        if err:raise ArithmeticError(('guard',err))
        get=lambda j:tuple(out[4*j:4*j+4])
        if certificate:return bytes(perm),tuple(u),tuple(v),[get(i) for i in range(256)]
        if reverse:
            if get(idx)!=a:raise ArithmeticError('anchor inverse')
            return four.transfer(get(bytes(perm).index(idx)),r,t,True)
        return get(perm[idx])
    def plan(self,origin,old16,plain16,XG,entries,mode='pcm'):
        ctx=_context(origin,XG,entries,mode)
        result={}
        for c,(r,t) in enumerate(four.residuals(old16,plain16)):
            a=tuple(digit(origin,i,c) for i in range(4))
            y=self.transfer(a,r,t,c,ctx)
            for i,(v,w) in enumerate(zip(a,y)):
                if v!=w:result[2*i+c]=v^w
        return result
    def inverse(self,origin,old16,plain16,XG,entries,plan,mode='pcm'):
        ctx=_context(origin,XG,entries,mode)
        if any(not 0<=index(j)<8 or not 0<=index(v)<S for j,v in plan.items()):raise ValueError('mask')
        return [self.transfer(tuple(digit(origin,i,c)^plan.get(2*i+c,0) for i in range(4)),
               r,t,c,ctx,True) for c,(r,t) in enumerate(four.residuals(old16,plain16))]
