from recover import *
from sameblock import solve
import random,time,sys,statistics
def fixture(n):
    v=random.Random(413).randbytes(n);z=zlib.compressobj(0,zlib.DEFLATED,-15)
    c=z.compress(v)+z.flush()
    return v,c,c[:10240]+b'X'*512+c[10240:51200]+b'Y'*512+c[51200:]
def run():
    logs=[]
    for n in (100000,120000,140000,200000):
        v,c,d=fixture(n)
        r,meta=fix(d,n,zlib.crc32(v),1024,0)
        require(r==c,'large mismatch')
        print(n,meta.get('diagonal',meta['two'])['hits'])
        logs.append(meta)
    rng=random.Random(542129);num=0
    for j in range(80):
        n=rng.randrange(720,2700);v=rng.randbytes(n) if j%5 else bytes(n)
        z=zlib.compressobj(0,zlib.DEFLATED,-15);d=z.compress(v)+z.flush()
        s=rng.choice([64,83,128]);ph=rng.randrange(s);L=len(d)
        a,b=sorted(rng.sample(list(range(5+(ph-5)%s,L+1,s)),2))
        G=s*rng.randint(2,5);x=rng.randrange(s,G,s)
        A=d[:a]+rng.randbytes(x)+d[a:b]+rng.randbytes(G-x)+d[b:]
        target=zlib.crc32(v)^(1 if j%13==0 else 0)
        found=solve(A,n,target,G,s,ph)
        truth=[]
        for i in range(ph,L+1,s):
            for k in range(i+s,L+1,s):
                for t in range(s,G,s):
                    num+=1
                    try:validate(A[:i]+A[i+t:k+t]+A[k+G:],n,target)
                    except (zlib.error,ValueError):continue
                    truth.append([i,t,k])
        require(found['hits']==sorted(truth),'small mismatch')
    return dict(large=logs,random=80,brute=num)
if __name__=='__main__':
    log=run();print('exact',log['random'],log['brute'])
    with Path(sys.argv[1] if len(sys.argv)>1 else 'my_diagonal.json').open('x',encoding='utf8') as f:json.dump(log,f,indent=1)