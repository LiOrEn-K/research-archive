"""Run locally: python -B replay.py [input.wav] [start_seconds] [linear_percent]."""
import json, wave,struct,sys
from pathlib import Path
from datetime import datetime
from core import *

def check(x,msg):
    if not x:raise ArithmeticError(msg)
def wavsave(p,data):
    with wave.open(str(p),'wb') as f:
        f.setparams((2,2,48000,0,'NONE','not compressed'))
        f.writeframes(struct.pack('<%dh'%len(data),*data))
def main():
    root=Path(__file__).resolve().parent
    builtin=len(sys.argv)==1
    if builtin:
        info=json.loads((root/'example.json').read_text('utf8'))
        src=root/'source.wav'
        start=info['start'];local=4096;target=info['target']; n=len(target)
    else:
        src=Path(sys.argv[1]);start=local=round(float(sys.argv[2])*48000) if len(sys.argv)>2 else 48000
        pct=int(sys.argv[3]) if len(sys.argv)>3 else 50
        if not 0<=pct<=99:raise ValueError('相对原增益百分数应为0至99')
        n=4800
        target=[G0-G0*(100-pct)*min(i,n-1-i,600)//60000 for i in range(n)]
    with wave.open(str(src),'rb') as f:
        if (f.getnchannels(),f.getsampwidth(),f.getframerate())!=(2,2,48000):
            raise ValueError('支持48 kHz、16位双声道PCM WAV')
        if local<4096 or local+n+48000>f.getnframes():raise ValueError('编辑点前需4096帧，后需完整编辑窗和1秒')
        f.setpos(local-4096)
        x=list(struct.iter_unpack('<hh',f.readframes(4096+n+48000)))
    window=x[4096:4096+n];old=[G0]*n
    mask=schedule(window,old,target,start)
    where=sorted(set(i//2 for i in mask))
    check(all(n-8<=i<n for i in where),'掩码越界')
    print('编辑起点（帧）：',start,'  窗口长度：',n,'  更改抖动的帧数：',len(where))
    result=[]
    for bits in DEPTHS:
        q=1<<(40-bits)
        pk=max([0]+[abs(((digit(start,i//2,i%2)^m)%q)-digit(start,i//2,i%2)%q) for i,m in mask.items()])
        def full(g,p=None):return render(x,[G0]*4096+g+[G0]*48000,bits,start-4096,p)
        y0,s0=full(old);y1,_=full(target);y2,s2=full(target,{8192+k:v for k,v in mask.items()})
        _,init=render(x[:4096],[G0]*4096,bits,start-4096)
        _,base=render(window,old,bits,start,st=init)
        yp,end=render(window,target,bits,start,mask,init)
        cached=y0[:8192]+yp+y0[-96000:]
        before=sum(u!=v for u,v in zip(y1[-96000:],y0[-96000:]))
        after=sum(u!=v for u,v in zip(y2[-96000:],y0[-96000:]))
        check(base==end and y2==cached and s0==s2 and after==0,'连续重算不一致')
        check(pk<=q//2 and y2[:-96016]==y1[:-96016],'扰动越界')
        if builtin:check(digest(y2)==info['hash'][str(bits)],'与独立C++结果不一致')
        print(bits,'位：尾部96000个通道样值，普通编辑差异',before,'，校正后',after,'，输入抖动改变量峰值',pk,'/',q)
        result.append(dict(bits=bits,before=before,after=after,peak=pk,step=q,old_state=base,new_state=end,sha_i32le=digest(y2)))
        if bits==16:saved=(y0,y1,cached)
    folder=Path.cwd()/('实测_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f'));folder.mkdir()
    for name,y in zip(('1_before','2_normal','3_patched'),saved):wavsave(folder/(name+'.wav'),y)
    (folder/'result.json').write_text(json.dumps(dict(start=start,n=n,mask=sorted(mask.items()),checks=result),indent=1),'utf8')
    print('通过：三个输出的末态和拼接均与连续计算一致。结果：',folder)
if __name__=='__main__':main()