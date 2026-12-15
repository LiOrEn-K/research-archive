// Native timing bridge for cost.py. Job holds trusted buffers owned by Python.
// g++ -std=c++17 -O3 -static -shared cost.cpp -o cost.dll
#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstddef>
#ifdef _WIN32
# define API extern "C" __declspec(dllexport)
#else
# define API extern "C"
#endif

using I = int64_t;
using U = uint32_t;
using Byte = uint8_t;
using Render = int (*)(const int16_t *,const int32_t *,int,int,int,const U *,I *,int32_t *);
using Rapid = int (*)(int,int,int,int,const I *,const I *,const I *,const I *,const I *,
                     Byte *,I *,I *);
using Cascade = int (*)(int,int,int,int,int,int,int,const I *,const I *,const I *,
                       const Byte *,int,uint16_t *,int *);
constexpr int mask=(1<<24)-1;
constexpr int layers=3;
enum { PACKED, PAIR, FOUR, RAPID, CASCADE, RESET, RERENDER };
enum { EDIT, PLAN, SOLVER };

// Pointers x,g,base[d] all start at the edit, not at frame zero.
// out[d] and suffix[d] make a two-piece view, with no suffix copy.
struct Job {
    Render render; Rapid rapid; Cascade cascade;
    const Byte *table;
    const int16_t *x;
    const int32_t *g;
    const I *entry,*target;
    const int32_t *base[layers];
    int32_t *out[layers];
    I *state;
    U *tape;
    const int32_t *suffix[layers];
    int start, n, remaining;
    int head, reused;
};
struct Query {
    I raw[4], xg[4], e[6], lo[4], to[4];
    int k,g,h,r,t,s,z,a2,a3;
};
struct Scratch {
    Query q[6];
    Byte perm[256]; I du[256],dv[256];
    uint16_t dest[4096]; int mapped[4*4096];
    I prior[12], plain[4];
};

static int digit(uint64_t k) {
    uint64_t z=k+0x9e3779b97f4a7c15ULL;
    z=(z^(z>>30))*0xbf58476d1ce4e5b9ULL;
    z=(z^(z>>27))*0x94d049bb133111ebULL;
    return int((z^(z>>31))&mask);
}
static int solver(Job &j,Scratch &w,int op,const Query &a) {
    if(op==RAPID)
        return j.rapid(a.k,a.g,a.h,1,a.lo,a.to,a.raw,a.xg,a.e+2*((a.k-12)/4),
                       w.perm,w.du,w.dv);
    // Each call builds the entire 4096-row block, including checks.
    return j.cascade(13,a.r,a.t,a.s,a.z,a.a2,a.a3,a.raw,a.xg,a.e,j.table,3,w.dest,w.mapped);
}
static int support(int op) {return op==PACKED?8:op==PAIR?2:4;}

// The complete plan starts at an ordinary terminal state, including all
// context assembly, full permutation calls and actual-row mask selection.
static int make_plan(Job &j,Scratch &w,int op) {
    const int m=support(op), left=j.n-m;
    for(int c=0;c<2;c++) {
        int e=int(j.target[2*c]-w.plain[2*c]);
        int f=int(j.target[2*c+1]-w.plain[2*c+1]);
        int r=(e-f)&mask, t=((m-1)*r-f)&mask;
        int a[8], b[8]={};
        const uint64_t key=4ULL*(j.start+left)+2*c;
        for(int i=0;i<m;i++) a[i]=digit(key+4*i);
        if(op==PAIR) {
            b[0]=(a[0]+r-t)&mask;b[1]=(a[1]+t)&mask;
        } else if(op==PACKED) {
            std::copy_n(a,8,b);
            for(int k=0;k<24;k++) {
                const int i=(k==15?2:k==19?4:k==23?6:0);
                // i is even. Work modulo 2^24, including after subtraction.
                const int v=(t>>k)&1, u=((r>>k)&1)^v;
                const int p=b[i]^(u<<k), q=b[i+1]^(v<<k);
                const int d=p-b[i], h=q-b[i+1];
                r=(r-d-h)&mask; t=(t-i*d-(i+1)*h)&mask;
                b[i]=p; b[i+1]=q;
            }
            if(r||t) return 21;
        } else {
            if(op==RAPID || op==CASCADE) {
                Query &z=w.q[op==RAPID?3*c:c];
                for(int i=0;i<4;i++) {
                    z.raw[i]=digit(key+4*i+1);
                    z.xg[i]=I(j.x[2*(left+i)+c])*j.g[left+i];
                }
                for(int d=0;d<3;d++)
                    std::copy_n(w.prior+4*(2-d)+2*c,2,z.e+2*d);
            }
            if(op==CASCADE) {
                Query &z=w.q[c];
                z.r=r;z.t=t;
                z.s=(a[0]+a[1]+a[2]+a[3])&mask;
                z.z=(a[1]+2*a[2]+3*a[3])&mask;
                z.a2=a[2]&~(0x333<<13);z.a3=a[3]&~(0x333<<13);
                if(int rc=solver(j,w,op,z))return 30+rc;
                int idx=0;
                for(int h=0;h<=8;h+=4) {
                    int k=13+h;
                    idx|=(4*((a[2]>>k)&3)+((a[3]>>k)&3))<<h;
                }
                std::copy_n(w.mapped+4*w.dest[idx],4,b);
            } else {
                for(int k=0;k<24;k+=4) {
                    int x=(a[0]>>k)&15, y=(a[1]>>k)&15;
                    int z=(a[2]>>k)&15, q=(a[3]>>k)&15;
                    int g=16*((x-z-2*q)&15)+((y+2*z+3*q)&15);
                    int h=16*(((g>>4)+r-t)&15)+((g+t)&15);
                    int row=16*z+q, code;
                    if(op==RAPID && k>=12) {
                        Query &u=w.q[3*c+(k-12)/4];
                        if(k!=12) {
                            const Query &v=w.q[3*c];
                            std::copy_n(v.raw,4,u.raw);
                            std::copy_n(v.xg,4,u.xg);
                            std::copy_n(v.e,6,u.e);
                        }
                        u.k=k;u.g=g;u.h=h;
                        for(int i=0;i<4;i++){u.lo[i]=a[i]&((1<<k)-1);u.to[i]=b[i];}
                        if(int rc=solver(j,w,op,u))return 40+rc;
                        code=w.perm[row];
                    } else code=j.table[256*(256*g+h)+row];
                    int p=code>>4, v=code&15;
                    int s=((h>>4)+p+2*v)&15, d=(h-2*p-3*v)&15;
                    b[0]|=s<<k;b[1]|=d<<k;b[2]|=p<<k;b[3]|=v<<k;
                    r-=(s-x)+(d-y)+(p-z)+(v-q);
                    t-=(d-y)+2*(p-z)+3*(v-q);
                    if((r&15)||(t&15))return 22;
                    r/=16;t/=16;
                }
            }
        }
        for(int i=0;i<m;i++) j.tape[2*i+c]=U(a[i]^b[i]);
    }
    return 0;
}
static int block(Job &j,int d,int pos,int n,const U *tape,I *state) {
    return j.render(j.x+2*pos,j.g+pos,n,16+4*d,j.start+pos,tape,state,j.out[d]+2*pos);
}
static int ordinary_prefix(Job &j,Scratch &w,int op) {
    int m=support(op);
    std::copy_n(j.entry,12,w.prior);
    for(int d=0;d<3;d++)
        if(int rc=block(j,d,0,j.n-m,nullptr,w.prior+4*d))return rc;
    std::copy_n(w.prior,4,w.plain);
    return block(j,0,j.n-m,m,nullptr,w.plain);
}
static int run(Job &j,Scratch &w,int op,int phase) {
    if(phase==SOLVER) {
        for(int i=0;i<(op==RAPID?6:2);i++)
            if(int rc=solver(j,w,op,w.q[i]))return 50+rc;
        return 0;
    }
    if(phase==PLAN) return make_plan(j,w,op);
    j.head=op==RERENDER?j.n+j.remaining:j.n;
    j.reused=op==RERENDER?0:j.remaining;
    if(op==RERENDER || op==RESET) {
        std::copy_n(j.entry,12,j.state);
        for(int d=0;d<3;d++)
            if(int rc=block(j,d,0,j.head,nullptr,j.state+4*d))return rc;
        if(op==RESET) std::copy_n(j.target,12,j.state);
    } else {
        if(int rc=ordinary_prefix(j,w,op))return rc;
        if(int rc=make_plan(j,w,op))return rc;
        const int m=support(op);
        std::copy_n(w.prior,12,j.state);
        for(int d=0;d<3;d++)
            if(int rc=block(j,d,j.n-m,m,j.tape,j.state+4*d))return rc;
        if(!std::equal(j.state,j.state+12,j.target))return 23;
    }
    for(int d=0;d<3;d++) j.suffix[d]=j.reused?j.base[d]+2*j.n:nullptr;
    return 0;
}

using Clock=std::chrono::steady_clock;
API int measure(Job *job,int op,int phase,int reps,double *ns) {
    if(!job||!ns||op<PACKED||op>RERENDER||phase<EDIT||phase>SOLVER||
       reps<1||job->n<8||job->start<0||job->remaining<0||
       I(job->start)+job->n+job->remaining>1000000000||
       (phase==SOLVER && op!=RAPID && op!=CASCADE)||(phase==PLAN&&op>CASCADE))return 60;
    Scratch w;
    Job &j=*job;
    if(phase!=EDIT) {
        if(int rc=ordinary_prefix(j,w,op))return rc;
        if(phase==SOLVER) if(int rc=make_plan(j,w,op))return rc;
    }
    auto *volatile call=&run;
    const auto start=Clock::now();
    for(int i=0;i<reps;i++) if(int rc=call(j,w,op,phase))return rc;
    *ns=std::chrono::duration<double,std::nano>(Clock::now()-start).count()/reps;
    return 0;
}
API double overhead() {
    const auto start=Clock::now();
    for(int i=0;i<100000;i++)Clock::now();
    return std::chrono::duration<double,std::nano>(Clock::now()-start).count()/100000;
}

API size_t job_size() { return sizeof(Job); }

// No cache flush is assumed. Read one byte per 64 bytes of a separate
// allocated arena immediately before each stream trial, outside the timer.
API uint64_t sweep(const volatile uint8_t *data,size_t n) {
    uint64_t sum=0;
    for(size_t i=0;i<n;i+=64) sum+=data[i];
    return sum;
}

