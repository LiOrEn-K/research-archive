from bench import mono,hashb,read,digest
from driver import H,np,ct,Path,D,sys
import time,statistics,json
def loadflow(path=D/'settle.dll'):
 f=ct.CDLL(str(Path(path).resolve())).settle
 f.argtypes=[ct.c_void_p]+[ct.c_int]*5+[ct.c_void_p,ct.c_int,ct.c_void_p]
 return f
def rolling(f,x,mode=5,w=4800,b=128,g=8):
 if x.ndim!=1 or x.dtype!=np.int16 or not x.flags.c_contiguous or not(0<len(x)<=500000000):raise ValueError('PCM16')
 for q,l,h in [(w,1,500000011),(b,16,4096),(g,1,8192),(mode,0,32)]:
  if not isinstance(q,int) or not l<=q<=h:raise ValueError('argument')
 cap=max(128,len(x)//32)
 for it in range(2):
  a=np.empty((cap,3),dtype=np.int64);s=np.empty(8,dtype=np.int64)
  z=f(x.ctypes.data,len(x),w,b,g,mode,a.ctypes.data,cap,s.ctypes.data)
  if z>0:return a[:z],s
  if z>=-1:break
  cap=-z-1
 raise ValueError('rolling')
def truth(x,w):
 # Independently convolve four phases. Prefix/suffix maxima of disjoint padded frames.
 n=len(x)+11;w=min(n,w)
 y=np.pad(x,(11,11)); out=[]; prev=-1
 for i in range(0,n-w+1,230400):
  k=min(n-w+1-i,230400); size=k+w-1
  data=y[i:i+size+11].astype('i8')
  y4=np.stack([np.abs(np.convolve(data,h,'valid'))for h in (H[0],H[1],H[1,::-1],H[0,::-1])],axis=1).reshape(-1)
  keys=(y4<<32)+(4294967295-np.arange(4*i,4*(i+size),dtype='i8'))
  W=4*w; nn=len(keys)-W+1
  # If this is not the last batch, include the 3 remaining fractional starts.
  if i+k<n-w+1:
   extra=y[i+size:i+size+12].astype('i8')[::-1]
   ks=[(abs(int(h@extra))<<32)+4294967295-(4*(i+size)+j)for j,h in enumerate((H[0],H[1],H[1,::-1]))]
   keys=np.r_[keys,np.array(ks,dtype=np.int64)];nn+=3
  grid=np.pad(keys,(0,(-len(keys))%W)).reshape(-1,W)
  first=np.maximum.accumulate(grid,axis=1).ravel()[W-1:W-1+nn]
  last=np.maximum.accumulate(grid[:,::-1],axis=1)[:,::-1].ravel()[:nn]
  win=np.maximum(first,last)
  win[win < (1<<32)]=0
  ind=np.r_[np.flatnonzero(win[1:]!=win[:-1]),nn-1]
  for j in ind:
   key=int(win[j]);end=int(j+4*i)
   if (key>>32)==0:key=0
   if prev==key:out[-1][0]=end
   else:out.append([end,key>>32,4294967295-(key&4294967295) if key else -1])
   prev=key
 return np.array(out,np.int64)
