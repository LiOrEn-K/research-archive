"""Independent 2-D rigid-body check of fixed standoff, including tilt of the screw axis.
All contact points are mathematical points. No transverse curvature or friction is modelled.
"""
import numpy as np,json
from pathlib import Path
N=10000
rnd=np.random.default_rng(7410911)
d=np.array([16,66,77],dtype=float)[None,:]
def u(a):return rnd.uniform(-a,a,(N,1))
h=u(1.5);ml=u(.005);mr=u(.005);kl=u(.0001);kr=u(.0001)
def series(reverse):
    # orient x-axis along body from feet towards probe.
    s=-1. if reverse else 1.
    def ref(x):return (h if reverse else 0)+(mr if reverse else ml)*s*x+(kr if reverse else kl)*x*x/2
    def other(x):return (0 if reverse else h)+(ml if reverse else mr)*s*x+(kl if reverse else kr)*x*x/2
    # At theta=0 the feet are at local z=0. Indexing sight is 4 mm above the foot plane.
    sn=np.zeros_like(d)
    for j in range(10):
        cs=np.sqrt(1-sn*sn)
        xa=(d-85)*cs+4*sn;xb=(d-121)*cs+4*sn
        sn=(ref(xa)-ref(xb))/36
    # z0 is the transformed foot-plane height at the screw axis.
    z0=ref(xa)+85*sn
    assert abs(z0-121*sn-ref(xb)).max()<1e-10
    tip=0
    for j in range(10):tip=(z0-other(d*cs+4*sn+tip*sn))/cs
    assert abs(z0-tip*cs-other(d*cs+4*sn+tip*sn)).max()<1e-10
    return tip+5.3
L,R=series(False),series(True)
def check(A,B):
 H=(B-A)/2;estimate=H[:,1:].mean(axis=1)
 e=np.abs(estimate-h[:,0]);return {'P95_mm':float(np.quantile(e,.95)),'max_mm':float(e.max())}
ans={'边界':'独立种子，二维刚体带倾角，针与支脚为点；无螺纹间隙、摩擦、纸片变形和横向曲率。不是实测。','样本':N,'seed':7410911,'连续行程':check(L,R),'按每格0.05mm取整':check(np.round(L*20)/20,np.round(R*20)/20)}
print(ans)
(Path(__file__).resolve().parent/'倾斜刚体复算.json').write_text(json.dumps(ans,indent=2,ensure_ascii=False),encoding='utf8')
