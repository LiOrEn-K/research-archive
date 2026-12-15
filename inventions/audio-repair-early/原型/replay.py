"""Standard-library replay. A new 48 kHz 16-bit stereo WAV needs python-flint."""
from pathlib import Path
from datetime import datetime
import sys,wave,json,struct,hashlib
from bridge import *
ROOT=Path(__file__).resolve().parent

def read(path):
    with wave.open(str(path),'rb') as f:
        if (f.getnchannels(),f.getsampwidth(),f.getframerate())!=(2,2,48000):
            raise ValueError('需要 48 kHz 双声道 16 位 PCM WAV')
        return list(struct.iter_unpack('<hh',f.readframes(f.getnframes())))
def check(ok,label):
    if not ok: raise RuntimeError(label)
def hashword(z):
    mask=(1<<64)-1
    z=(z+0x9E3779B97F4A7C15)&mask
    z=((z^(z>>30))*0xBF58476D1CE4E5B9)&mask
    z=((z^(z>>27))*0x94D049BB133111EB)&mask
    return z^(z>>31)

def render(x,g,bits,origin,st=(0,0,0,0)):
    e=list(st); q=1<<(40-bits)
    y=[]
    check(len(x)==len(g),'增益长度')
    for n,(samples,level) in enumerate(zip(x,g)):
        for j,value in enumerate(samples):
            k=4*(n+origin)+2*j
            d=hashword(k)%q-hashword(k+1)%q
            u=value*level+2*e[j*2]-e[j*2+1]+d
            code=(u+q//2)//q
            check(-(1<<(bits-1))<=code<(1<<(bits-1)),'溢出')
            e[j*2+1]=e[j*2]; e[j*2]=u-code*q
            y.append(code)
    return y,e

def write(path,y):
    with wave.open(str(path),'wb') as f:
        f.setparams((2,2,48000,0,'NONE','not compressed'))
        f.writeframes(struct.pack('<%dh'%len(y),*y))
def digest(y):
    return hashlib.sha256(struct.pack('<%di'%len(y),*y)).hexdigest()
def main():
    builtin=len(sys.argv)==1 or sys.argv[1].startswith('curve')
    if builtin:
        data=json.loads((ROOT/'example.json').read_text('utf8'))
        x=read(ROOT/'source.wav')
        k=data['start'];target=data['curve'];b=data['bank'];n=len(target)
        if len(sys.argv)>1:target=edit(n,int(sys.argv[1][-1]))
        default=len(sys.argv)==1
    else:
        raw=read(sys.argv[1]); n=4800
        k=round(float(sys.argv[2])*48000) if len(sys.argv)>2 else max(24000,len(raw)//3)
        check(k>=24000 and k+n+48000<=len(raw),'位置前需有0.5秒，后需有1.1秒')
        x=raw[k-24000:k+n+48000]
        b=build(table(x[24000:24000+n]),limit=32)
        target=edit(n,1);default=False
    a=table(x[24000:24000+n]);old=[G0]*n
    check(validate(a,b,32),'预计算表')
    z,delta=control(a,b,old,target,limit=32)
    check(z[:16]==target[:16] and z[-16:]==target[-16:],'保护帧')
    print('起始帧',k,'编辑长度',n,'帧；上限 32；证明上界',max(b['bound']),'本次实际峰值',max(map(abs,delta)))
    if default:
        p=group(a,40,16,'plain')
        # The original bank has a strict bottleneck in the left DC projection.
        cap=32*sum(abs(center(groupvec(a,g)[0],S)) for g in p)
        need=abs(center(sum((G0-t)*r[0] for t,r in zip(target,a)),S))
        check(need>cap,'原始分组不可达反证')
        print('原始分组的投影容量',cap,'小于本次需要',need)
    x=x[24000-4096:]
    folder=ROOT/('输出_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f'));folder.mkdir()
    rows=[]
    for bits in (16,20,24):
        def full(y):return render(x,[G0]*4096+y+[G0]*48000,bits,k-4096)
        y0,s0=full(old); y1,_=full(target); y2,s2=full(z)
        _,entry=render(x[:4096],[G0]*4096,bits,k-4096)
        _,past=render(x[4096:4096+n],old,bits,k,entry)
        patch,state=render(x[4096:4096+n],z,bits,k,entry)
        cached=y0[:8192]+patch+y0[-96000:]
        before=sum(u!=v for u,v in zip(y1[-96000:],y0[-96000:]))
        after=sum(u!=v for u,v in zip(y2[-96000:],y0[-96000:]))
        check(past==state and y2==cached and s0==s2 and after==0,'连续重算不一致')
        if default:check(digest(y2)==data['ref']['pcm'+str(bits)],'与独立 C++ 输出不一致')
        print(bits,'位，尾部96000个通道样值：不校正时差异',before,'校正后差异',after)
        rows.append(dict(bits=bits,raw=before,corrected=after,state=state,sha_i32le=digest(y2)))
        if bits==16:
            for name,y in [('1_before',y0),('2_normal',y1),('3_patched',cached)]:write(folder/(name+'.wav'),y)
    (folder/'result.json').write_text(json.dumps(dict(start=k,length=n,old=G0,requested=target,implemented=z,results=rows),indent=1),'utf8')
    print('通过。结果目录：',folder)
if __name__=='__main__':main()
