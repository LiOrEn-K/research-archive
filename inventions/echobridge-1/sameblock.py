"""Exact secondary search for two cuts inside one stored block of an all-stored stream.
Order-aware factorization, using a virtual diagonal (removing G at a single site).
No user source is modified. Coordinates are byte offsets in the raw stream.
"""
from pathlib import Path
import sys,zlib,json,struct
def header(d,i):
    if i<0 or i+5>len(d):return
    b,n,inv=struct.unpack_from('<BHH',d,i)
    if b&6 or n^inv!=65535:return
    return i+5,i+5+n,bool(b&1)
def suffix(d,i,final):
    chunks=[]
    if final:return b'' if i==len(d) else None
    while i<len(d):
        t=header(d,i)
        if t is None:return
        h,k,last=t
        if k>len(d):return
        chunks.append(d[h:k])
        if last:return b''.join(chunks) if k==len(d) else None
        i=k
def solve(d,n,crc,G,step,phase):
    if not (0<=n<=5000000 and 64<=step<=32768 and 0<=phase<step and 2*step<=G<len(d)<=24000000 and G%step==0 and len(d)-G<=2000000):
        raise ValueError('range')
    i=0;prefix=bytearray();hits=[];calls=0;checks=0;eligible=0;traces=0
    while i<len(d)-G:
        t=header(d,i)
        if not t:break
        h,k,last=t
        if k+G>len(d):break
        # The candidate block ends at raw k+G. Remaining bytes must be literals.
        traces+=len(d)-k-G
        if traces>300000000:raise ValueError('suffix budget')
        rest=suffix(d,k+G,last)
        if rest is not None and len(prefix)+k-h+len(rest)==n:
            grid=range(h+(phase-h)%step,k+1,step)
            if len(grid)>=2:
                end=grid[-1];prior=zlib.crc32(prefix)
                eligible+=len(grid)*(len(grid)-1)//2*(G//step-1)
                if (calls+len(grid)*(G//step))*(1+n)>8000000000:raise ValueError('diagonal budget')
                def val(a,x,b):
                    nonlocal calls
                    calls+=1
                    return zlib.crc32(rest,zlib.crc32(d[h:a]+d[a+x:b+x]+d[b+G:k+G],prior))
                diag={b:val(b,0,b) for b in grid}
                for x in range(step,G,step):
                    table={}
                    for b in grid:
                        # C(a,b) = C(a,end) xor C(b,end) xor C(b,b)
                        axis=val(b,x,end)
                        for a in table.get(crc^axis^diag[b],()):
                            checks+=1
                            if checks*(1+n)>1000000000:raise ValueError('hit budget')
                            test=d[:a]+d[a+x:b+x]+d[b+G:]
                            o=zlib.decompressobj(-15);out=o.decompress(test,n+1)
                            if o.eof and not o.unconsumed_tail and not o.unused_data and len(out)==n and zlib.crc32(out)==crc:
                                hits.append([a,x,b])
                        table.setdefault(axis,[]).append(b)
        if last:break
        prefix.extend(d[h:k]);i=k
    return dict(scope='same_stored_only',hits=sorted(hits),grid=eligible,crc_probes=calls,zlib=checks)
if __name__=='__main__':
    f,n,c,g,s,p=sys.argv[1:]
    print(json.dumps(solve(Path(f).read_bytes(),int(n),int(c,16),int(g),int(s),int(p))))