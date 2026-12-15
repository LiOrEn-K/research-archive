"""Create a PCM WAV cache and patch a real segment. Requires Python 3.10+ only.
python -B wavpatch.py input.wav 1.0 0.10 50
The directory is always new. No source file is opened for writing.
"""
import argparse,struct,datetime,json,sys,wave
from pathlib import Path
from core import *
def store(values,b):
    if b==16:return struct.pack('<%dh'%len(values),*values)
    return b''.join((v<<(24-b)).to_bytes(3,'little',signed=True) for v in values)
def header(n,b):
    width=2 if b==16 else 3
    pcm=bytes.fromhex('0100000000001000800000aa00389b71')
    fmt=struct.pack('<HHIIHHHHI',65534,2,48000,96000*width,2*width,width*8,22,b,3)+pcm
    size=n*2*width
    return b'RIFF'+struct.pack('<I',size+60)+b'WAVEfmt '+struct.pack('<I',40)+fmt+b'data'+struct.pack('<I',size)
def read(f,n):
    x=list(struct.iter_unpack('<hh',f.readframes(n)))
    if len(x)!=n: raise ValueError('源音频截断')
    return x
def check(ok,msg):
    if not ok:raise RuntimeError(msg)
def main():
    cli=argparse.ArgumentParser(description='双声道 PCM 局部编辑。用数字指定起点秒数、长度秒数、相对原增益百分数。')
    cli.add_argument('source',type=Path);cli.add_argument('start',type=float)
    cli.add_argument('seconds',type=float);cli.add_argument('percent',type=int)
    u=cli.parse_args();start=round(u.start*48000);n=round(u.seconds*48000)
    with wave.open(str(u.source),'rb') as src:
        length=src.getnframes()
        check((src.getnchannels(),src.getsampwidth(),src.getframerate())==(2,2,48000),'需要16位、48 kHz、双声道PCM WAV')
        check(0<=start and 8<=n<=480000 and start+n<length and length*6<2**32-60 and 0<=u.percent<=100,'窗口、百分数或文件大小越界')
        parent=Path.cwd()/('局部导出_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
        parent.mkdir()
        src.setpos(start);x=read(src,n)
        fade=min(600,n//4)
        target=[G0-G0*(100-u.percent)*min(i,n-i-1,fade)//(100*fade) for i in range(n)]
        plan=schedule(x,[G0]*n,target,start)
        records=[]
        # The cache is created once per bit depth. Store the old checkpoint;
        # any bytes after the patch offset are never rewritten in the file.
        for b in DEPTHS:
            src.rewind();st=[0]*4;state0=state1=None;path=parent/('edit%d.wav'%b)
            size=4 if b==16 else 6
            version=sha256()
            with path.open('xb') as f:
                f.write(header(length,b));i=0
                for limit in (start,start+n,length):
                    while i<limit:
                        m=min(limit-i,32768)
                        y,st=render(read(src,m),[G0]*m,b,i,st=st)
                        block=store(y,b);f.write(block);version.update(block);i+=m
                    if limit==start:state0=st[:]
                    if limit==start+n:state1=st[:]
            patch,new=render(x,target,b,start,plan,state0)
            check(new==state1,'新旧窗末状态不符，未应用补丁')
            with path.open('r+b') as f:
                f.seek(68+start*size);f.write(store(patch,b))
            # Disk bytes vs fresh, uninterrupted recomputation. Compare the entire file.
            src.rewind();i=0;st=[0]*4;finger=sha256()
            with path.open('rb') as f:
                check(f.read(68)==header(length,b),'文件头')
                while i<length:
                    m=min(32768,length-i);a=read(src,m)
                    levels=[target[j-start] if start<=j<start+n else G0 for j in range(i,i+m)]
                    z={2*(start-i)+k:v for k,v in plan.items() if 0<=2*(start-i)+k<2*m}
                    y,st=render(a,levels,b,i,z,st)
                    chunk=f.read(size*m)
                    check(chunk==store(y,b),'文件与连续渲染不一致')
                    finger.update(chunk);i+=m
                check(f.read(1)==b'','尾部')
            print(b,'位：全文件核对一致，缓存建好后只写回',size*n,'字节')
            records.append(dict(depth=b,old_end=state1,new_end=new,entry=state0,reference_pcm_sha256=version.hexdigest(),pcm_bytes_sha256=finger.hexdigest(),write_bytes=size*n))
    (parent/'edit.json').write_text(json.dumps(dict(origin=start,length=n,percent=u.percent,source=str(u.source.name),
        fade=fade,base_gain=G0,mask=sorted(plan.items()),files=records,word_rule="R7-splitmix64-counter",seed=0,widths=WIDTHS),indent=1,ensure_ascii=False),'utf8')
    print('输出目录：',parent)
if __name__=='__main__':main()