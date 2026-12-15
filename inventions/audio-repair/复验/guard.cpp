// R10: restricted permutations of full 24-bit destinations of a fixed bijection.
// Build a single translation unit. Include rapid.cpp even when not building rapid.dll.
#include "rapid.cpp"
#include <cstdlib>
namespace guard {
constexpr int MASK=(1<<24)-1;
using Row=int[4];
struct Records { Row x[256]; int y[256][3][4]; };
int pick(int i,int p){
    int z=0;
    for(int j=0;j<4;j++){int b=p&-p;p-=b;if(i&(1<<j))z|=b;}
    return z;
}
void codes(Records& a,int i,const I *B,const I *xg,const I *entry){
    for(int h=0;h<3;h++){
        int q=1<<(16+4*h);
        I e=entry[2*h],f=entry[2*h+1];
        for(int l=0;l<4;l++){
            I v=xg[l]%q+2*e-f+(a.x[i][l]&(q-1))-(B[l]&(q-1));
            int t=int((v+q/2+4*q)/q)-4;
            a.y[i][h][l]=t; f=e;e=v-I(q)*t;
        }
    }
}
void anchor(const int *a,int *dest,int r,int t,const uint8_t *table){
    for(int k=0;k<24;k+=4){
        int x=(a[0]>>k)&15,y=(a[1]>>k)&15,z=(a[2]>>k)&15,w=(a[3]>>k)&15;
        int g=16*((x-z-2*w)&15)+((y+2*z+3*w)&15);
        int h=16*(((g>>4)+r-t)&15)+((g+t)&15);
        int code=table[((g*256+h)*256)+16*z+w];
        int v=code>>4,b=code&15,c=((h>>4)+v+2*b)&15,d=(h-2*v-3*b)&15;
        dest[0]|=c<<k;dest[1]|=d<<k;dest[2]|=v<<k;dest[3]|=b<<k;
        r=(r-(c-x)-(d-y)-(v-z)-(b-w))/16;
        t=(t-(d-y)-2*(v-z)-3*(b-w))/16;
    }
}
inline int sse(const int *a,const int *b){
   int r=0;for(int l=0;l<4;l++){int d=a[l]-b[l];r+=d*d;}return r;
}
// All destinations come from the same pair of FULL modular moments. The
// actual tape rank is not an input. Every diagonal edge is available.
int matrix(int mask,int r,int t,int S0,int S1,int x2,int x3,const I *B,
           const I *xg,const I *entry,const uint8_t *table,int limit,
           int flags,uint8_t *perm,int64_t *du,int64_t *dv,int *out){
    Records A={},D={}; Matrix C;
    for(int i=0;i<256;i++){
        int z=x2|pick(i>>4,mask),w=x3|pick(i&15,mask);
        Row& a=A.x[i];a[2]=z;a[3]=w;
        a[0]=(S0-S1+z+2*w)&MASK; a[1]=(S1-2*z-3*w)&MASK;
        anchor(a,D.x[i],r,t,table);
        for(int l=0;l<4;l++)out[4*i+l]=D.x[i][l];
        codes(A,i,B,xg,entry);codes(D,i,B,xg,entry);
    }
    for(int i=0;i<N;i++){
        int budget[3],high[3]={},cnt[3]={};
        for(int h=0;h<3;h++){
            budget[h]=sse(A.y[i][h],D.y[i][h]);
            for(int l=0;l<4;l++){
                int v=abs(A.y[i][h][l]-D.y[i][h][l]);
                high[h]=std::max(high[h],v);cnt[h]+=int(v!=0);
            }
        }
        for(int j=0;j<N;j++){
            bool ok=true;int cost=0;
            for(int h=0;h<3&&ok;h++){
                int m=(1<<(16+4*h))-1;
                int e=sse(A.y[i][h],D.y[j][h]);
                if((flags&1)&&e>budget[h]){ok=false;break;}
                cost+=e;int peak=0,nonzero=0;
                for(int l=0;l<4;l++){
                    if(5*abs((A.x[i][l]&m)-(D.x[j][l]&m))>2*m){ok=false;break;}
                    int v=abs(A.y[i][h][l]-D.y[j][h][l]);
                    peak=std::max(peak,v);nonzero+=int(v!=0);
                }
                if((flags&2)&&(peak>high[h]||nonzero>cnt[h]))ok=false;
            }
            if(limit && ok){
                for(int l=0;l<4;l++)for(int k=0;k<24;k+=4)
                    if(abs(((A.x[i][l]>>k)&15)-((D.x[j][l]>>k)&15))>6)ok=false;
            }
            if(ok && cost>144)return 2;
            C.a[i][j]=ok?U(cost):INF;
            if(i==j && !ok)return 3;
        }
    }
    Matching match;U u[N],price[N];
    if(!solve(C,match,u,price)||!verify(C,match.p,u,price))return 4;
    for(int i=0;i<N;i++){perm[i]=uint8_t(match.p[i]);du[i]=u[i];dv[i]=-int(price[i]);}
    return 0;
}
}
API int guard4(int mask,int r,int t,int s0,int s1,int x2,int x3,const int64_t *B,
               const int64_t *xg,const int64_t *entry,const uint8_t *table,int limit,
               int flags,uint8_t *perm,int64_t *u,int64_t *v,int *out){
    using namespace guard;
    if(mask<=0||mask>MASK||__builtin_popcount((unsigned)mask)!=4||x2<0||x3<0||x2>MASK||x3>MASK||
       (x2&mask)||(x3&mask)||!B||!xg||!entry||!table||!perm||!u||!v||!out||
       r<0||r>MASK||t<0||t>MASK||s0<0||s0>MASK||s1<0||s1>MASK)return 1;
    for(int i=0;i<6;i++){int h=1<<(15+4*(i/2));if(entry[i]<-h||entry[i]>=h)return 1;}
    return matrix(mask,r,t,s0,s1,x2,x3,B,xg,entry,table,limit,flags,perm,u,v,out);
}
