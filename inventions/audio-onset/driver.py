"""All input channels use a continuous history. No discarding the last 11 windows."""
from pathlib import Path
import ctypes as ct,hashlib,numpy as np,sys,os
D=Path(__file__).resolve().parent
H=np.asarray([[14,90,-161,272,-487,1125,7964,-838,390,-218,122,-68],[-239,240,-424,730,-1364,3810,6388,-1641,832,-477,271,-155]],np.int64)
def ref(x,bins):
 n=len(x)+11
 if not bins:bins=n
 res=np.empty(((n+bins-1)//bins,2),np.int64)
 # Independent convolution: pad by eleven raw samples on each side, without resetting the FIR at report boundaries.
 y=np.pad(x,(11,11))
 batch=max(1,400000//bins)*bins
 for start in range(0,n,batch):
  count=min(n-start,batch)
  w=y[start:start+count+11].astype(np.int64)
  out=np.stack([np.abs(np.convolve(w,h,mode='valid'))for h in (H[0],H[1],H[1,::-1],H[0,::-1])],axis=-1)
  blocks=(count+bins-1)//bins
  if count%bins:out=np.pad(out,((0,bins-count%bins),(0,0)))
  out=out.reshape(blocks,-1)
  idx=out.argmax(axis=-1)
  a=start//bins
  res[a:a+blocks,0]=out[np.arange(blocks),idx]
  res[a:a+blocks,1]=idx+4*(start+np.arange(blocks)*bins)
 return res
def load(name):
 lib=ct.CDLL(str(D/name))
 lib.scan.argtypes=[ct.c_void_p,ct.c_int,ct.c_int,ct.c_int,ct.c_int,ct.c_void_p,ct.c_int]
 lib.portable.argtypes=lib.scan.argtypes
 lib.inverse.argtypes=[ct.c_int,ct.c_int,ct.c_int,ct.c_void_p]
 return lib
def scan(lib,x,bins=4800,mode=5,B=128,portable=False):
 if x.dtype!=np.int16 or not x.flags.c_contiguous or x.ndim!=1 or not(0<len(x)<=500000000):raise ValueError('需要连续的单声道 int16 PCM')
 if not 0<=bins<=500000011:raise ValueError('分段长度不合适')
 n=(len(x)+10)//bins+1 if bins else 1
 a=np.empty((n,6),np.int64)
 if (lib.portable if portable else lib.scan)(x.ctypes.data,len(x),B,mode,bins,a.ctypes.data,n)!=n:raise ValueError('scan refused')
 return a