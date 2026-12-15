"""独立将支脚落在曲面上，通过两支点直线外推至指定触针位置。单位 mm。
纯软件，未连接量仪；抽样分布是待验证的设计假设，不能用于推断实物精度。"""
import numpy as np
from pathlib import Path
import json,csv
out=Path(__file__).resolve().parent
N=20000
rng=np.random.default_rng(20261211)
def uniform(half,shape=(N,1)):return rng.uniform(-half,half,shape)
height=uniform(1.5)
slopeL,slopeR=uniform(.005),uniform(.005)
kL,kR=uniform(.00010),uniform(.00010)
offsets=np.array([[16.,66.,77.]])
def side(x,right):
    return (height+slopeR*x+kR*x*x/2) if right else (slopeL*x+kL*x*x/2)
# 两种朝向使用同一件打印件的几何尺寸和共同零位。每次落脚与纸片读数误差独立。
def run(jitter):
    u=85+jitter*uniform(.30);v=121+jitter*uniform(.30)
    mark=offsets+jitter*uniform(.30,(N,3))
    zero=5.3+jitter*uniform(.25)
    values=[]
    for right in (False,True):
        direction=-1 if right else 1
        d=mark+jitter*uniform(.50,(N,3))
        x=direction*d;xu=direction*(d-u);xv=direction*(d-v)
        pu=side(xu,right)+jitter*(uniform(.015,(N,3))+uniform(.015,(N,3)))/2
        pv=side(xv,right)+jitter*uniform(.015,(N,3))
        line=pu+(x-xu)*(pu-pv)/(xu-xv)
        reading=zero+line-side(x,not right)+jitter*uniform(.05,(N,3))
        values.append(np.round(reading*20)/20 if jitter else reading)
    a,b=values; H=(b-a)/2; hhat=H[:,1:].mean(axis=1)
    e=H[:,1]-(1573*H[:,0]+4100*H[:,2])/5673
    ok=((a>=1)&(a<=9)&(b>=1)&(b<=9)).all(axis=1)
    # V2. For quantized readings, decide thresholds in integer graduation units.
    avg=(a+b)/2
    t=avg[:,1]-(11*avg[:,0]+50*avg[:,2])/61
    if jitter:
        ai=np.rint(a*20).astype('int64');bi=np.rint(b*20).astype('int64')
        z=bi-ai; m=ai+bi
        R=np.abs(5673*z[:,1]-1573*z[:,0]-4100*z[:,2])
        T=np.abs(61*m[:,1]-11*m[:,0]-50*m[:,2])
        old=ok&(R<=6*5673)
        use=old&(T<=6*61)&(5*(61*R+5673*T)<=36*5673*61)
        legal=(np.abs(z[:,1]+z[:,2])<=120)
    else:
        old=ok&(np.abs(e)<=.15)
        use=old&(np.abs(t)<=.15)&(np.abs(e)+np.abs(t)<=.18);legal=(np.abs(hhat)<=1.50)
    output=use&legal
    def err(w,idx=ok):
        r=np.abs(w-height[:,0])[idx]
        return {key:float(val) for key,val in zip(['中位','P95','最大'],np.percentile(r,[50,95,100]))}
    ans={'全量':N,'六读均在行程内':int(ok.sum()),'行程内且仅半差残差不超过0.15':int(old.sum()),'旧版含量程放行':int((old&legal).sum()),'新版双残差通过':int(use.sum()),'新版含量程放行':int(output.sum()),'新版提示复测':int((~output).sum()),'近缝16单档半差':err(H[:,0]),'66单档半差':err(H[:,1]),'77单档半差':err(H[:,2]),'双档均值':err(hhat),'所有样本最大误差':float(np.max(np.abs(hhat-height[:,0]))),'新版放行部分':err(hhat,output)}
    if jitter:
        with (out/'扰动模型逐例.csv').open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f);w.writerow('真值 左16 左66 左77 右16 右66 右77 估计值 半差残差 行程通过 均值残差 新版放行'.split());w.writerows(np.round(np.column_stack((height,a,b,hhat,e,ok,t,output)),7))
    return ans
a=run(0);b=run(1)
assert a['所有样本最大误差']<1e-8
assert b['六读均在行程内']/N>=.95 and b['双档均值']['P95']<=.20
# 反例1：沿接缝横向 (y) 右侧曲率 0.001 /mm、左侧横向平直。
# 三个纵向档均被抬高，残差为零；反例2：单次支脚污染。
u,v=85,121
bent=v/(v-u)*.001*15**2/4
foul=v/(v-u)*.1/2
r={'条件':'小角度竖直触针模型，非实测；仅主方向曲率。程序中的误差界为假定值。','随机种子':20261211,'理想':a,'扰动':b,'反例':{'横弯三档共同偏差':bent,'横弯残差':0,'一档一次两前脚垫高0.1对该档半差的影响':foul}}
(out/'几何试验.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(r,ensure_ascii=False))
