"""Run on local PCM from prepare.py. E.g. python bench.py folder results.csv library.dll"""
import sys,subprocess,ctypes as ct,hashlib,json,time,csv,random
from pathlib import Path
import numpy as np
from core import *

t=time.perf_counter
class Engine:
 def __init__(self,path):
    self.lib=ct.CDLL(str(Path(path).resolve()))
    self.lib.render.argtypes=[ct.c_void_p]*2+[ct.c_int]*3+[ct.c_void_p]*3
    self.lib.render24.argtypes=self.lib.render.argtypes
    self.lib.bench_render.argtypes=self.lib.render.argtypes+[ct.c_int,ct.POINTER(ct.c_double)]
 def run(self,x,g,bits,origin,st=(0,0,0,0),plan=None,reps=None,hi=False):
    origin=index(origin);bits=index(bits)
    if bits not in DEPTHS or not 0<=origin<2**31 or not 0<len(x)<2**31:
        raise ValueError("C index range")
    if reps is not None and not 1<=index(reps)<2**31:raise ValueError("repetitions")
    def integers(z,dtype,low,high):
        raw=np.asarray(z)
        if raw.dtype.kind not in ('i','u') or raw.size==0 or int(raw.min())<low or int(raw.max())>high:
            raise ValueError("invalid integer array")
        return np.ascontiguousarray(raw,dtype=dtype)
    if hi and reps is not None:raise ValueError('no C timer for PCM24')
    x=integers(x,'<i4',-8388608,8388607) if hi else integers(x,'<i2',-32768,32767)
    g=integers(g,'<i4',0,61440 if hi else 15*S//16)
    z=integers(st,'<i8',-S,S).copy()
    if x.shape!=(len(g),2) or g.shape!=(len(x),) or z.shape!=(4,):raise ValueError("shape")
    y=np.empty(x.shape,'<i4')
    mask=np.zeros(2*len(x),dtype="<u4") if plan else None
    for i,z0 in (plan or {}).items():
        i=index(i);z0=index(z0)
        if not (0<=i<len(mask) and 0<=z0<S): raise ValueError("mask")
        mask[i]=z0
    args=x.ctypes.data,g.ctypes.data,len(x),bits,origin,(mask.ctypes.data if plan else None),z.ctypes.data,y.ctypes.data
    if reps:
        ns=ct.c_double()
        if self.lib.bench_render(*args,reps,ct.byref(ns)):raise ValueError('timer')
        return ns.value/1e6
    status=(self.lib.render24 if hi else self.lib.render)(*args)
    if status:raise ValueError(('render status',status))
    return y,z.tolist()

def ffcurve(x):
    # Measure the actual linked compressor gain on a constant probe, controlled
    # by the stereo recording; also verify multiplication against real output.
    x=np.ascontiguousarray(x,'<i2')
    fx="sidechaincompress=threshold=0.00390625:ratio=4:attack=5:release=120:link=maximum:knee=1"
    graph=("[0:a]aformat=sample_fmts=dbl,asplit=4[main][probe][sc][sc2];"
        "[probe]aeval=0.5|0.5[unit];[unit][sc]"+fx+"[a];[main][sc2]"+fx+
        "[b];[a][b]amerge=inputs=2[out]")
    cmd=['ffmpeg','-v','error','-nostdin','-f','s16le','-ar','48000','-ac','2','-i','-',
        '-filter_complex',graph,'-map','[out]','-f','f64le','-']
    y=np.frombuffer(subprocess.check_output(cmd,input=x.tobytes()),'<f8').reshape(-1,4)
    if len(y)!=len(x):raise ValueError("filter length")
    k=y[:,0]*2
    if (not np.isfinite(y).all() or np.max(abs(y[:,0]-y[:,1]))>1e-12 or
        np.max(abs(y[:,2:]-x.astype(float)*k[:,None]/32768))>1e-10):raise ArithmeticError("FFmpeg")
    return np.rint(k*G0).astype('<i4')

