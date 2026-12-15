"""Forward-only query. An inverse needs dual.py with the full dual.dll."""
from dual import Dual
from adapt import _I,_P,_U8,_aux,_vec
from guard import anchors
from core import S
from operator import index
import ctypes as ct
from pathlib import Path
class Query(Dual):
    def __init__(self,dll):
        self.f=ct.CDLL(str(Path(dll).resolve())).both4
        self.f.argtypes=[ct.c_int]*7+[_P]*3+[ct.POINTER(_U8),_P,ct.POINTER(ct.c_int)]
        self.f.restype=ct.c_int
        self.off=13;self.anchor=anchors();self.prev=None
    def transfer(self,a,r,t,c,context,reverse=False,certificate=False):
        if reverse or certificate:raise ValueError('use the full table')
        origin,products,entries,mode=context
        if c not in (0,1) or mode!='pcm':raise ValueError('channel or mode')
        a=_vec(a,4,0,S);r=index(r)%S;t=index(t)%S
        x=a
        m=0x333<<self.off
        raw=(_I*4)(*_aux(origin,c));xg=(_I*4)(*(z[c] for z in products))
        entry=(_I*6)(*(v for b in (24,20,16) for v in entries[b][2*c:2*c+2]))
        s=sum(x)%S;z=(x[1]+2*x[2]+3*x[3])%S
        out=(ct.c_int*4)()
        if self.prev is None:raise ValueError('missing reference')
        prev=(_I*6)(*(v for b in (24,20,16) for v in self.prev[b][2*c:2*c+2]))
        idx=0
        for j in (0,4,8):
            k=self.off+j
            idx|=(4*((x[2]>>k)&3)+((x[3]>>k)&3))<<j
        err=self.f(r,t,s,z,x[2]&~m,x[3]&~m,idx,raw,xg,entry,self.anchor,prev,out)
        if err:raise ArithmeticError(('query',err))
        return tuple(out)
