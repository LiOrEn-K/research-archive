// R9 fast branch. Build: g++ -O3 -std=c++17 -shared -static rapid.cpp -o rapid.dll
// Same ABI as assign.cpp. Objective and dual units are pure PCM SSE (pcm=1)
// or digit SSE (pcm=0). There is no secondary objective. Ties follow row,
// queue and column order; the output need not equal the weighted version.
#include <algorithm>
#include <cstdint>
#include <limits>
#if defined(__GNUC__) && defined(__x86_64__) && !defined(RAPID_SCALAR)
#include <immintrin.h>
#define FAST __attribute__((target("avx2")))
#endif
#ifdef _WIN32
#define API extern "C" __declspec(dllexport)
#else
#define API extern "C"
#endif

namespace {
using I = int64_t;
using U = uint16_t;
using W = uint64_t;
constexpr int N=256;
constexpr U INF=std::numeric_limits<U>::max();

struct Points {
    int16_t digit[4][N], val[4][N];
};

void make(Points &a, int group, int k, const I *low, const I *B,
          const I *xg, const I *entry, bool pcm) {
    const I q=I(16)<<k;
    for(int i=0;i<N;++i) {
        const int z=i/16, w=i%16;
        a.digit[0][i]=(group/16+z+2*w)%16;
        a.digit[1][i]=(group%16-2*z-3*w+80)%16;
        a.digit[2][i]=z; a.digit[3][i]=w;
    }
    I e[N], f[N];
    std::fill_n(e,N,entry[0]);
    std::fill_n(f,N,entry[1]);
    for(int l=0;l<4;++l) {
        if(!pcm) {
            std::copy_n(a.digit[l],N,a.val[l]);
            continue;
        }
        // The common quotient xg[l]/q cancels in both the error and the
        // code difference. 4q makes the shifted expression nonnegative.
        const I v=xg[l]%q+low[l]-B[l]%q;
        for(int i=0;i<N;++i) {
            const I raw=v+(I(a.digit[l][i])<<k)+2*e[i]-f[i];
            const I code=((raw+q/2+4*q)>>(k+4))-4;
            a.val[l][i]=int16_t(code);
            f[i]=e[i]; e[i]=raw-q*code;
        }
    }
}

struct Bits {
    W a[4];
    void reset(int j) { a[j>>6]&=~(W(1)<<(j&63)); }
    bool has(int j) const { return (a[j>>6]>>(j&63))&1; }
    int first(Bits b) const {
        for(int z=0;z<4;++z)
            if(W w=a[z]&b.a[z]) return 64*z+__builtin_ctzll(w);
        return -1;
    }
};
constexpr Bits ALL={{~W(0),~W(0),~W(0),~W(0)}};
struct Matrix { U a[N][N]; };

// All feasible costs are <=144 in word mode, <=64 in PCM mode. Start
// with nonnegative row potentials and zero column prices. Each price and
// row potential increases by at most the increase of the dual total.
// Thus both are <=256*144, and legal costs plus prices fit in 16 bits.
// Saturation preserves forbidden edges and excluded columns at INF.
inline U plus(U x, U y) { return U(std::min(int(INF),int(x)+int(y))); }

void build(Matrix &C, const Points &a, const Points &b) {
    for(int i=0;i<N;++i) {
        for(int j=0;j<N;++j) {
            int16_t peak=0, s=0;
            for(int l=0;l<4;++l) {
                int16_t d=a.digit[l][i]-b.digit[l][j];
                peak=std::max(peak,int16_t(d<0?-d:d));
                int16_t y=a.val[l][i]-b.val[l][j];
                s=int16_t(s+y*y);
            }
            C.a[i][j]=peak<=6 ? U(s) : INF;
        }
    }
}

U minval(const U *cost, const U *price) {
    U smallest=INF;
    for(int j=0;j<N;++j) smallest=std::min(smallest,plus(cost[j],price[j]));
    return smallest;
}
Bits tight(const U *cost, const U *price, U u) {
    Bits out={};
    for(int j=0;j<N;++j)
        if(plus(cost[j],price[j])==u) out.a[j>>6]|=W(1)<<(j&63);
    return out;
}

#ifdef FAST
FAST U fast_min(const U *cost, const U *price) {
    __m256i mn=_mm256_set1_epi16(-1);
    for(int i=0;i<N;i+=16) {
        __m256i x=_mm256_loadu_si256((const __m256i*)(cost+i));
        __m256i y=_mm256_loadu_si256((const __m256i*)(price+i));
        mn=_mm256_min_epu16(mn,_mm256_adds_epu16(x,y));
    }
    __m128i both=_mm_min_epu16(_mm256_castsi256_si128(mn),_mm256_extracti128_si256(mn,1));
    return U(_mm_extract_epi16(_mm_minpos_epu16(both),0));
}
FAST Bits fast_tight(const U *cost, const U *price, U u) {
    Bits out={};
    const __m256i target=_mm256_set1_epi16(short(u));
    for(int i=0;i<N;i+=32) {
        __m256i mask[2];
        for(int k=0;k<2;++k) {
            int j=i+16*k;
            __m256i x=_mm256_loadu_si256((const __m256i*)(cost+j));
            __m256i y=_mm256_loadu_si256((const __m256i*)(price+j));
            mask[k]=_mm256_cmpeq_epi16(_mm256_adds_epu16(x,y),target);
        }
        __m256i z=_mm256_packs_epi16(mask[0],mask[1]);
        z=_mm256_permute4x64_epi64(z,0xd8);
        out.a[i>>6]|=W(uint32_t(_mm256_movemask_epi8(z)))<<(i&63);
    }
    return out;
}
#endif

// Work in the zero-reduced-cost graph. A failed search reaches only
// matched columns whose owners are reached rows. This closed set cannot
// occur on a later augmenting path in the same phase, so skip it.
struct Matching {
    int p[N], owner[N];
    Bits free=ALL, open;
    int reached[N], n;
    void initial(const Bits *adj) {
        for(int i=0;i<N;++i) {
            int j=adj[i].first(free);
            p[i]=j;
            if(j>=0) { owner[j]=i; free.reset(j); }
        }
    }
    void phase(const Bits *adj) {
        int queue[N], parent[N];
        open=ALL; n=0;
        for(int root=0;root<N;++root) if(p[root]<0) {
            Bits unseen=open;
            int head=0, count=1, end=-1;
            queue[0]=root;
            while(head<count) {
                int i=queue[head++];
                end=adj[i].first(free);
                if(end>=0) { parent[end]=i; break; }
                for(int z=0;z<4;++z) {
                    W fresh=adj[i].a[z]&unseen.a[z];
                    unseen.a[z]^=fresh;
                    while(fresh) {
                        int j=64*z+__builtin_ctzll(fresh);
                        fresh&=fresh-1;
                        parent[j]=i; queue[count++]=owner[j];
                    }
                }
            }
            if(end<0) {
                open=unseen;
                std::copy_n(queue,count,reached+n);
                n+=count;
                continue;
            }
            free.reset(end);
            do {
                int i=parent[end], prev=p[i];
                p[i]=end; owner[end]=i; end=prev;
            } while(end>=0);
        }
    }
};

bool solve(const Matrix &C, Matching &m, U *u, U *price) {
    auto minimum=minval;
    auto zero=tight;
#ifdef FAST
    if(__builtin_cpu_supports("avx2")) { minimum=fast_min; zero=fast_tight; }
#endif
    Bits adj[N];
    std::fill_n(price,N,U(0));
    for(int i=0;i<N;++i) {
        u[i]=minimum(C.a[i],price);
        if(u[i]==INF) return false;
        adj[i]=zero(C.a[i],price,u[i]);
    }
    m.initial(adj);
    int sum_delta=0;
    for(;;) {
        m.phase(adj);
        if(!m.n) return true;
        U exposed[N];
        for(int j=0;j<N;++j) exposed[j]=m.open.has(j)?price[j]:INF;
        int delta=INF;
        for(int z=0;z<m.n;++z) {
            int i=m.reached[z];
            int best=minimum(C.a[i],exposed);
            if(best!=INF) delta=std::min(delta,best-u[i]);
        }
        if(delta<=0 || (sum_delta+=delta)>N*144) return false;
        // Raise u on reached rows and price=-v on reached columns.
        // Unreached rows only lose tight edges to reached columns.
        for(int j=0;j<N;++j) if(!m.open.has(j)) price[j]+=delta;
        for(Bits &row:adj)
            for(int z=0;z<4;++z) row.a[z]&=m.open.a[z];
        for(int z=0;z<m.n;++z) {
            int i=m.reached[z];
            u[i]+=delta;
            adj[i]=zero(C.a[i],price,u[i]);
        }
    }
}

bool verify(const Matrix &C, const int *p, const U *u, const U *price) {
    bool seen[N]={};
    I primal=0, dual=0;
    for(int i=0;i<N;++i) {
        int j=p[i];
        if(j<0 || j>=N || seen[j] || C.a[i][j]==INF ||
           C.a[i][j]+price[j]!=u[i]) return false;
        seen[j]=true;
        primal+=C.a[i][j]; dual+=int(u[i])-price[i];
        if(minval(C.a[i],price)<u[i]) return false;
    }
    return primal==dual;
}
} // namespace

API int assign4(int k,int g,int h,int pcm,const int64_t *src_low,
                const int64_t *dst_low,const int64_t *B,const int64_t *xg,
                const int64_t *entry,uint8_t *perm,int64_t *u,int64_t *v) {
    if((k!=12 && k!=16 && k!=20) || g<0 || g>=N || h<0 || h>=N ||
       (pcm!=0 && pcm!=1) || !src_low || !dst_low || !B || !xg ||
       !entry || !perm || !u || !v) return 1;
    const I m=I(1)<<k;
    for(int l=0;l<4;++l)
        if(src_low[l]<0 || src_low[l]>=m || dst_low[l]<0 || dst_low[l]>=m ||
           B[l]<0 || B[l]>=(I(1)<<24)) return 1;
    for(int j=0;j<2;++j) if(entry[j]<-8*m || entry[j]>=8*m) return 1;
    Matrix C;
    Points src,dst;
    make(src,g,k,src_low,B,xg,entry,pcm);
    make(dst,h,k,dst_low,B,xg,entry,pcm);
    build(C,src,dst);
    Matching match;
    U rows[N], prices[N];
    if(!solve(C,match,rows,prices)) return 3;
    if(!verify(C,match.p,rows,prices)) return 4;
    for(int i=0;i<N;++i) {
        perm[i]=uint8_t(match.p[i]); u[i]=rows[i]; v[i]=-int(prices[i]);
    }
    return 0;
}
