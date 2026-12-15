// R9. MinGW-w64: g++ -O3 -std=c++17 -shared -static assign.cpp -o assign.dll
#include <algorithm>
#include <cstdint>
#include <memory>
#include <new>
#ifdef _WIN32
#define API extern "C" __declspec(dllexport)
#else
#define API extern "C"
#endif

namespace {
using I = int64_t;
constexpr int N=256, D=6, M=1+N*4*D*D;
constexpr I INF=I(1)<<60;
struct Point {
    int d[4];
    I y[4];
};

// The caller supplies one 4-frame channel, never an observed row index.
// k counts the fixed low bits; q is the feedback modulus at this output depth.
void trajectories(Point *P, int group, int k, const I *low, const I *B,
                  const I *xg, const I *entry, bool pcm) {
    const I q=I(16)<<k;
    for(int i=0;i<N;++i) {
        const int z=i/16, w=i%16;
        int *d=P[i].d;
        d[0]=(group/16+z+2*w)%16;
        d[1]=(group%16-2*z-3*w+80)%16;
        d[2]=z; d[3]=w;
        if(!pcm) continue;
        I e=entry[0], f=entry[1];
        for(int l=0;l<4;++l) {
            const I A=low[l]+(I(d[l])<<k);
            // Split at q to avoid overflow even for an extreme signed xg.
            // u + q/2 + 4q is nonnegative, so division rounds down.
            const I u=xg[l]%q+2*e-f+A-(B[l]%q);
            const I code=(u+q/2+4*q)/q-4;
            P[i].y[l]=xg[l]/q+code;
            f=e; e=u-q*code;
        }
    }
}

struct Edge { int j, cost; };
struct Row {
    int n;
    // Last two digits identify a column; each has at most 13 choices.
    Edge edges[(2*D+1)*(2*D+1)];
};
struct Graph { Row rows[N]; };

void build(Graph &G, const Point *src, const Point *dst, bool pcm) {
    for(int i=0;i<N;++i) {
        Row &row=G.rows[i]; row.n=0;
        const int *a=src[i].d;
        for(int z=std::max(0,a[2]-D); z<=std::min(15,a[2]+D); ++z)
        for(int w=std::max(0,a[3]-D); w<=std::min(15,a[3]+D); ++w) {
            const int j=z*16+w;
            const int *b=dst[j].d;
            const int x=a[0]-b[0], y=a[1]-b[1];
            if(x < -D || x>D || y < -D || y>D) continue;
            int digits=x*x+y*y+(a[2]-z)*(a[2]-z)+(a[3]-w)*(a[3]-w);
            int codes=0;
            if(pcm) for(int l=0;l<4;++l) {
                // Same XG and B, errors in [-q/2,q/2), |A-A'|<q.
                // The rounded codes differ by at most 4.
                int diff=int(src[i].y[l]-dst[j].y[l]);
                codes+=diff*diff;
            }
            // Each coordinate has the same digit sum in all groups. Over a
            // permutation, word SSE = fixed low SSE * N + digits SSE * 2^(2k).
            // M exceeds the largest possible total digit SSE.
            row.edges[row.n++]={j,codes*M+digits};
        }
    }
}

// Shortest augmenting paths. u[i]+v[j] <= cost(i,j), with equality on
// matched edges. Initial row and column reductions leave many tight edges.
bool solve(const Graph &G, int *p, I *u, I *v) {
    int owner[N];
    std::fill_n(p,N,-1);
    std::fill_n(owner,N,-1);
    std::fill_n(v,N,INF);
    for(int i=0;i<N;++i) {
        const Row &row=G.rows[i];
        u[i]=INF;
        for(int a=0;a<row.n;++a) u[i]=std::min(u[i],I(row.edges[a].cost));
        if(u[i]==INF) return false;
        for(int a=0;a<row.n;++a) {
            Edge e=row.edges[a];
            v[e.j]=std::min(v[e.j],e.cost-u[i]);
        }
    }
    for(int j=0;j<N;++j) if(v[j]==INF) return false;
    for(int i=0;i<N;++i) {
        const Row &row=G.rows[i];
        for(int a=0;a<row.n;++a) {
            Edge e=row.edges[a];
            if(owner[e.j]<0 && u[i]+v[e.j]==e.cost) {
                owner[e.j]=i; p[i]=e.j; break;
            }
        }
    }

    for(int root=0;root<N;++root) if(p[root]<0) {
        I dist[N]; int parent[N], visited[N], count=0;
        bool closed[N]={};
        std::fill_n(dist,N,INF);
        int i=root, end=-1;
        I length=0;
        for(;;) {
            const Row &row=G.rows[i];
            for(int a=0;a<row.n;++a) {
                Edge e=row.edges[a];
                const I candidate=length+e.cost-u[i]-v[e.j];
                if(!closed[e.j] && candidate<dist[e.j]) {
                    dist[e.j]=candidate; parent[e.j]=i;
                }
            }
            // Equal distance: prefer a free column, then lower column index.
            int best=-1;
            I next=INF;
            for(int j=0;j<N;++j) if(!closed[j] && dist[j]!=INF) {
                if(dist[j]<next || (dist[j]==next && owner[j]<0 && owner[best]>=0)) {
                    best=j; next=dist[j];
                }
            }
            if(best<0) return false;
            length=next;
            if(owner[best]<0) { end=best; break; }
            closed[best]=true; visited[count++]=best;
            i=owner[best];
        }
        u[root]+=length;
        for(int a=0;a<count;++a) {
            int j=visited[a];
            I change=length-dist[j];
            u[owner[j]]+=change; v[j]-=change;
        }
        while(end>=0) {
            int r=parent[end], prev=p[r];
            owner[end]=r; p[r]=end; end=prev;
        }
    }
    return true;
}

// Verify the primal permutation, every admissible dual inequality,
// complementary slackness and equality of the two objective values.
bool certify(const Graph &G, const int *p, const I *u, const I *v) {
    bool used[N]={};
    I primal=0, dual=0;
    for(int i=0;i<N;++i) {
        if(p[i]<0 || p[i]>=N || used[p[i]]) return false;
        used[p[i]]=true;
        dual+=u[i]+v[i];
        const Row &row=G.rows[i];
        bool found=false;
        for(int a=0;a<row.n;++a) {
            Edge e=row.edges[a];
            const I slack=e.cost-u[i]-v[e.j];
            if(slack<0) return false;
            if(e.j==p[i]) {
                if(slack!=0) return false;
                found=true; primal+=e.cost;
            }
        }
        if(!found) return false;
    }
    return primal==dual;
}
} // namespace

// Inputs: k=12/16/20, g,h=0..255, pcm=0/1, four vectors of 4 words,
// entry[2]. Outputs valid on success only: perm[256], u[256], v[256].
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
    std::unique_ptr<Graph> graph(new(std::nothrow) Graph);
    if(!graph) return 2;
    Point src[N], dst[N]; int p[N];
    trajectories(src,g,k,src_low,B,xg,entry,pcm);
    trajectories(dst,h,k,dst_low,B,xg,entry,pcm);
    build(*graph,src,dst,pcm);
    if(!solve(*graph,p,u,v)) return 3;
    if(!certify(*graph,p,u,v)) return 4;
    for(int i=0;i<N;++i) perm[i]=uint8_t(p[i]);
    return 0;
}
