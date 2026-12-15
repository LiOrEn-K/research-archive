"""Black-box tests. Do unmodified real FFmpeg renderers need this particular patch?"""
from study import *
def convert(x,method):
    z=x.astype('<f8')*(57345.0/(65536*8388608))
    cmd=['ffmpeg','-hide_banner','-nostdin','-v','warning','-f','f64le','-ar','48000','-ac','2','-i','-',
         '-af','aresample=osf=s16:dither_method='+method,'-ar','48000','-ac','2','-f','s16le','-']
    job=subprocess.run(cmd,input=z.tobytes(),capture_output=True,check=True)
    if b'not available' in job.stderr or b'using triangular' in job.stderr: raise RuntimeError(job.stderr)
    ans=np.frombuffer(job.stdout,'<i2').reshape(-1,2)
    ensure(ans.shape==x.shape,'ffmpeg size')
    return ans
def signal(eng,f):
    x,y,_,_=ff24(f)
    st,n=next((i,n) for i,n in ranges(x,y) if 4<=n<=7 and i+n>=4104 and i+n+48000<=len(x))
    end=st+n;z=x.copy();z[st:end]=y[st:end]
    rows=[]
    g=np.full(len(x),57345,'<i4')
    def out(v,plan=None):return eng.run(v,g,16,0,plan=plan,hi=True)[0]
    for method in ('none','triangular','triangular_hp','shibata','low_shibata','ours','four'):
        if method in ('ours','four'):
            a=out(x)
            mask=None
            if method=='four':
                state=lambda w:eng.run(w[:end],g[:end],16,0,hi=True)[1]
                mask={2*(end-4)+i:v for i,v in plan4(4,end-4,state(x),state(z)).items()}
            b=out(z,mask);again=out(x)
        else:
            a=convert(x,method);b=convert(z,method);again=convert(x,method)
        ensure(np.array_equal(a,again) and np.array_equal(a[:st],b[:st]),'repeatability/prefix')
        t=np.flatnonzero(np.any(a[end:]!=b[end:],axis=1))
        # Residual over complete ordinary 16-bit render. Raw LSB, NOT loudness.
        err=a.astype('f8')-x.astype('f8')*(57345/(2**24))
        rows.append(dict(file=f.stem,start=st,n=n,method=method,post_frames=len(x)-end,
            patch_changed=int(np.count_nonzero(a[st:end]!=b[st:end])),
            post_changed=int(np.count_nonzero(a[end:]!=b[end:])),last=int(t[-1]+1) if len(t) else 0,
            post1s=int(np.count_nonzero(a[end:end+48000]!=b[end:end+48000])),
            final_second=int(np.count_nonzero(a[-48000:]!=b[-48000:])),
            rms_ordinary=float(np.sqrt(np.mean(err**2))),
            original=sha(a.astype('<i4')),edited=sha(b.astype('<i4'))))
    return rows
if __name__=='__main__':
    eng=Engine(sys.argv[1]);load_cert(Path(__file__).with_name('pairs.bin'))
    rows=[]
    for name in sys.argv[3:]:
        for path in sorted(Path(name).iterdir()):
            if path.suffix.lower() not in ('.flac','.mp3','.wav'):continue
            sub=signal(eng,path)
            print(path.name,[a['post_changed'] for a in sub],flush=True)
            rows.extend(sub)
    write(Path(sys.argv[2]),rows)
