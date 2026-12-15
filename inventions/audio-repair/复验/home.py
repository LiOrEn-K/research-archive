"""R10.2: fresh reference for every connected interval. Python 3.10+, stdlib only.
Default demo; or python home.py FILE.wav --edit START_FRAME LENGTH RELATIVE_PERCENT
Repeat --edit for overlaps. Last selected gain wins. No input overwritten.
"""
import argparse,struct,datetime,json,sys
from pathlib import Path
from drift import advance,next_delta
from core import G0,S,DEPTHS,render,digest,digit,sha256
from four import plan4,load_cert,CERT_SHA
from portable import local as safe_local
def store(values,b):
    if b==16:return struct.pack('<%dh'%len(values),*values)
    return b''.join((v<<(24-b)).to_bytes(3,'little',signed=True) for v in values)
def header(n,b):
    w=2 if b==16 else 3
    fmt=struct.pack('<HHIIHHHHI',65534,2,48000,96000*w,2*w,w*8,22,b,3)+bytes.fromhex('0100000000001000800000aa00389b71')
    size=n*2*w
    return b'RIFF'+struct.pack('<I',size+60)+b'WAVEfmt '+struct.pack('<I',40)+fmt+b'data'+struct.pack('<I',size)
def check(ok,msg):
    if not ok:raise RuntimeError(msg)
def read_pcm(path):
    # Validate the WAVE header before deriving any sample count. A rounded
    # byte width alone does not establish signed PCM16 or channel layout.
    with path.open('rb') as f:
        end=f.seek(0,2);f.seek(0)
        check(44<=end<=32*1024**2,'需要普通 RIFF WAV，含元数据不超过32 MiB')
        magic,size,kind=struct.unpack('<4sI4s',f.read(12))
        check(magic==b'RIFF' and kind==b'WAVE' and size+8==end,'WAV 标记或 RIFF 长度不符')
        fmt=False;data=None
        while f.tell()<end:
            check(end-f.tell()>=8,'子块头截断')
            name,n=struct.unpack('<4sI',f.read(8))
            stop=f.tell()+n+(n&1)
            check(stop<=end,'WAV 子块越过文件末端')
            if name==b'fmt ':
                check(not fmt and n in (16,18,40),'重复或不支持的 fmt 块')
                buf=f.read(n)
                tag,ch,hz,rate,align,bits=struct.unpack_from('<HHIIHH',buf)
                check((ch,hz,rate,align,bits)==(2,48000,192000,4,16),'需要双声道16位48kHz PCM WAV')
                if tag==1:
                    check(n==16 or (n==18 and buf[16:]==bytes(2)),'PCM 扩展长度不符')
                else:
                    check(tag==65534 and n==40 and buf[24:]==bytes.fromhex('0100000000001000800000aa00389b71'),'不支持该编码')
                    extra,valid,mask=struct.unpack_from('<HHI',buf,16)
                    check((extra,valid)==(22,16) and mask in (0,3),'扩展位数或左右声道布局有误')
                fmt=True
            elif name==b'data':
                check(fmt and data is None and n%4==0 and 0<n<=480000*4,'需要单段、完整且不超过10秒的PCM')
                data=f.read(n);check(len(data)==n,'样值不足')
            f.seek(stop)
        check(data is not None,'缺少样值')
    return list(struct.iter_unpack('<hh',data))
def group_runs(runs):
    out=[]
    for a,b in sorted(runs):
        if a<0 or b<=a:raise ValueError('invalid interval')
        if out and a<=out[-1][1]:out[-1][1]=max(out[-1][1],b)
        else:out.append([a,b])
    return out
def build(levels,edits):
    runs=[]
    for a,n,p in edits:
        check(a>=0 and n>=1 and a+n<=len(levels) and 0<=p<=100,'编辑范围或百分数越界')
        # A gain relative to original, not multiplication by the preceding edit.
        fade=min(600,n//8)
        levels[a:a+n]=[G0-G0*(100-p)*min(i,n-1-i,fade)//(100*fade) if fade else G0-G0*(100-p)//100 for i in range(n)]
        runs.append((a,a+n))
    return group_runs(runs)
def run(x,levels,runs,origin,outdir,check_hash=None,safe=True):
    N=len(x);original=[G0]*N
    check(len(levels)==N and 0<N<=480000 and origin>=0,'样本数或偏移越界')
    check(runs==group_runs(runs) and all(b<=N for a,b in runs),'区间未归并')
    gate=bytearray(N)
    for a,b in runs:gate[a:b]=bytes([1])*(b-a)
    check(all(g==G0 or gate[i] for i,g in enumerate(levels)),'选区外有输入变化')
    report=dict(algorithm='guarded' if safe else 'fixed',origin=origin,frames=N,windows=runs,mode='patch',masks=[],checks=[])
    plan={};cache={};states={}
    # Anchor every component to the untouched source; never XOR over a previous mask.
    for bits in DEPTHS:
        block=[];state=(0,0,0,0);start=0
        for a,b in runs:
            y,state=render(x[start:a],original[start:a],bits,origin+start,st=state);block.extend(y)
            entry=state
            y,state=render(x[a:b],original[a:b],bits,origin+a,st=entry);block.extend(y)
            states[bits,a]=(entry,state)
            start=b
        y,state=render(x[start:],original[start:],bits,origin+start,st=state);block.extend(y)
        cache[bits]=block
    delta=(0,0,0,0);last=0
    for a,b in runs:
        entry,old=states[16,a]
        predicted=advance(delta,a-last);last=b
        _,plain=render(x[a:b],levels[a:b],16,origin+a,st=entry)
        delta=next_delta(predicted,b-a,plain,old)
        if plain==old:continue
        if b-a<4:
            report['mode']='ordinary_full';plan.clear();break
        p=(safe_local(x[a:b],levels[a:b],origin+a,{i:states[i,a][0] for i in DEPTHS},old,plain,delta=predicted) if safe else plan4(b-a,origin+a,old,plain))
        plan.update({2*a+i:z for i,z in p.items()})
    report['masks']=sorted(plan.items())
    check(all(gate[k//2] for k in plan),'掩码越界')
    for bits in DEPTHS:
        q=1<<(40-bits)
        step=max([0]+[abs((digit(origin,k//2,k%2)^m)%q-digit(origin,k//2,k%2)%q) for k,m in plan.items()])
        check(5*step<=2*(q-1),'抖动字差超过上限')
        normal,_=render(x,levels,bits,origin)
        fresh,_=render(x,levels,bits,origin,plan)
        if check_hash:check(digest(fresh)==check_hash[str(bits)],'样例散列不一致')
        base=cache[bits];w=4 if bits==16 else 6
        def tail(v):
            return sum(y!=z for y,z in zip(v[2*runs[-1][1]:],base[2*runs[-1][1]:]))
        path=outdir/('edited_%d.wav'%bits)
        nwrite=0
        with path.open('xb') as fp:fp.write(header(N,bits));fp.write(store(base,bits))
        if report['mode']=='patch':
            with path.open('r+b') as fp:
                for a,b in runs:
                    entry,old=states[bits,a]
                    patch,end=render(x[a:b],levels[a:b],bits,origin+a,
                        {k-2*a:v for k,v in plan.items() if 2*a<=k<2*b},entry)
                    check(end==old,'分支末态不一致')
                    fp.seek(68+w*a);nwrite+=fp.write(store(patch,bits))
        else:
            with path.open('r+b') as fp:
                fp.seek(68);nwrite=fp.write(store(normal,bits))
        check(path.read_bytes()==header(N,bits)+store(fresh,bits),'磁盘缓存与连续重算不一致')
        rec=dict(bits=bits,ordinary_tail=tail(normal),new_tail=tail(fresh),written=nwrite,peak=step,q=q,
                 pcm_sha_i32=digest(fresh),wav_sha=sha256(path.read_bytes()).hexdigest())
        report['checks'].append(rec)
        print(bits,'位 | 普通编辑尾段差异',tail(normal),'→ 本次',tail(fresh),'| 缓存建好后写入',nwrite,'字节 | 全文件复算通过')
        if bits==16:
            for name,y in [('before_16',base),('ordinary_16',normal)]:
                with (outdir/(name+'.wav')).open('xb') as fp:fp.write(header(N,bits));fp.write(store(y,bits))
    return report
def main():
    cli=argparse.ArgumentParser(description='48kHz双声道16位PCM，最多10秒、含元数据最多32 MiB。帧号从0开始。')
    cli.add_argument('source',nargs='?',type=Path);cli.add_argument('--edit',type=int,nargs=3,action='append')
    cli.add_argument('--fixed',action='store_true',help='使用固定四帧对照')
    u=cli.parse_args();root=Path(__file__).resolve().parent
    load_cert(root/'pairs.bin')
    check(bool(u.source)==bool(u.edit),'请同时指定源WAV与--edit 起点 长度 百分比，或都不指定')
    path=u.source or root/'source.wav'
    x=read_pcm(path);N=len(x)
    levels=[G0]*N;origin=0;ref=None
    if u.source:
        runs=build(levels,u.edit)
    else:
        meta=json.loads((root/'example.json').read_text('utf8'));a=4096
        origin=meta['start']-a;b=a+len(meta['target']);levels[a:b]=meta['target'];runs=[[a,b]]
        ref=meta['hash4' if u.fixed else 'guard_hash']
    outdir=Path.cwd()/('复验_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    tmp=outdir.with_suffix('.partial');tmp.mkdir()
    result=run(x,levels,runs,origin,tmp,ref,not u.fixed)
    # Canonical PCM and edit sequence bind the record to its exact audio input.
    result.update(schema='R10.2',edits=u.edit,input=path.name,base_gain=G0,
        input_pcm_sha=sha256(b''.join(struct.pack('<hh',*v) for v in x)).hexdigest(),
        gain_sha=sha256(struct.pack('<%di'%N,*levels)).hexdigest(),
        profile='pcm16x2-48000/Q24/round-half-up/feedback-2,-1/splitmix64-v1',
        certificate_sha=CERT_SHA)
    (tmp/'result.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),'utf8')
    tmp.rename(outdir)
    print('模式：',('原窗写回' if result['mode']=='patch' else '存在不足4帧且余数未闭合的选区。保留普通编辑，整段重算。'))
    print('文件夹：',outdir)
if __name__=='__main__':
    try:main()
    except (RuntimeError,OSError,ValueError) as err:
        print('验证未通过：',err,file=sys.stderr)
        sys.exit(1)
