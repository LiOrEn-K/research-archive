"""Build a compact offline witness, then check every edge separately. Python 3.10+."""
import sys,os
from pathlib import Path
from four import match
from hashlib import sha256
def build():
    buf=bytearray()
    for g in range(256):
        for h in range(g+1,256):buf.extend(match(g,h))
    return bytes(buf)
def certify(data):
    # Independent enumeration by direct moments. No call to point/group/match.
    groups=[[] for _ in range(256)]
    for c in range(16):
        for d in range(16):
            for a in range(16):
                for b in range(16):
                    m0=a+b+c+d;m1=b+2*c+3*d
                    groups[16*((m0-m1)%16)+m1%16].append((a,b,c,d))
    if len(data)!=8355840 or any(len(group)!=256 for group in groups):raise ValueError('length')
    off=peak=0;rank=set(range(256))
    for g,A in enumerate(groups):
        for h in range(g+1,256):
            B=groups[h];mapping=data[off:off+256];off+=256
            if set(mapping)!=rank:raise ValueError(('collision',g,h))
            for i,j in enumerate(mapping):
                a,b,c,d=A[i];x,y,z,w=B[j]
                peak=max(peak,abs(x-a),abs(y-b),abs(z-c),abs(w-d))
    if peak>6:raise ValueError('bound')
    print('nonidentity unordered pairs',off//256,'matched edges',off,'peak',peak,'sha256',sha256(data).hexdigest(),flush=True)
if __name__=='__main__':
    p=Path(sys.argv[1])
    if len(sys.argv)==3 and sys.argv[2]=='build':
        data=build();certify(data)
        if p.exists():
            if p.read_bytes()!=data:raise ValueError('existing witness differs')
        else:
            tmp=p.with_suffix('.tmp');tmp.write_bytes(data);os.replace(tmp,p)
    else:certify(p.read_bytes())
