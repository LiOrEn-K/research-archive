"""Complete 4096-point block. The actual row is used only after assignment."""
from guard import Guard,anchors
from adapt import _I,_P,_U8,_aux,_vec
from operator import index
import ctypes as ct
import four
from core import S
class Dual(Guard):
    def __init__(self,dll,off=13):
        self.f=ct.CDLL(str(dll)).dual4
        self.f.argtypes=[ct.c_int]*7+[_P]*3+[ct.POINTER(_U8),_P,
              ct.POINTER(ct.c_uint16),ct.POINTER(ct.c_int)]
        self.f.restype=ct.c_int
        self.off=index(off)
        if off!=13:raise ValueError('settings')
        self.anchor=anchors();self.prev=None
    def reference(self,states):
        # A solver instance is local to one timeline/worker.
        from adapt import _context
        self.prev=_context(0,[(0,0)]*4,states,'pcm')[2]
        return self
    def transfer(self,a,r,t,c,context,reverse=False,certificate=False):
        origin,products,entries,mode=context
        if c not in (0,1) or mode!='pcm':raise ValueError('channel or mode')
        a=_vec(a,4,0,S);r=index(r)%S;t=index(t)%S
        x=four.transfer(a,r,t,True) if reverse else a
        m=0x333<<self.off
        raw=(_I*4)(*_aux(origin,c));xg=(_I*4)(*(z[c] for z in products))
        entry=(_I*6)(*(v for b in (24,20,16) for v in entries[b][2*c:2*c+2]))
        s=sum(x)%S;z=(x[1]+2*x[2]+3*x[3])%S
        perm=(ct.c_uint16*4096)();out=(ct.c_int*16384)()
        if self.prev is None:raise ValueError('missing reference')
        prev=(_I*6)(*(v for b in (24,20,16) for v in self.prev[b][2*c:2*c+2]))
        err=self.f(self.off,r,t,s,z,x[2]&~m,x[3]&~m,raw,xg,entry,self.anchor,prev,perm,out)
        if err:raise ArithmeticError(('cascade',err))
        get=lambda j:tuple(out[4*j:4*j+4])
        if certificate:return tuple(perm),[get(i) for i in range(4096)]
        idx=0
        for j in (0,4,8):
            k=self.off+j
            idx|=(4*((x[2]>>k)&3)+((x[3]>>k)&3))<<j
        if reverse:
            if get(idx)!=a:raise ArithmeticError('anchor inverse')
            return four.transfer(get(tuple(perm).index(idx)),r,t,True)
        return get(perm[idx])
