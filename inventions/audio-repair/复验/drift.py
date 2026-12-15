"""Virtual ordinary playback: signed differences modulo the largest step."""
MOD=1<<24
def advance(delta,n):
    if n<0:raise ValueError('time reversal')
    out=[]
    for i in (0,2):
        a,b=map(int,delta[i:i+2]);jump=n*(a-b)
        out.extend(((a+jump)%MOD,(b+jump)%MOD))
    return tuple(out)
def shifted(states,delta):
    return {b:tuple((int(x)+int(d)+q//2)%q-q//2 for x,d in zip(states[b],delta))
        for b in (16,20,24) for q in [1<<(40-b)]}
def next_delta(delta,n,local16,old16):
    carried=advance(delta,n)
    return tuple((z+int(u)-int(v))%MOD for z,u,v in zip(carried,local16,old16))
