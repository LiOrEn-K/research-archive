// R10.1: 4096 rows, three in-place families of 16-way redistributions.
// Compile this translation unit alone, with guard.cpp and rapid.cpp alongside.
#include "guard.cpp"
#include <memory>
#include <cstring>
namespace cascade {
constexpr int M=4096,F=100000;
struct Vector { int a[4]; int y[3][4]; };
struct Tape { Vector x[M],d[M]; int dest[M]; };
struct Loss {int ss,pk,count;};
inline Loss loss(const int *a,const int *b){
    int s=0,p=0,n=0;
    for(int i=0;i<4;i++){int v=abs(a[i]-b[i]);s+=v*v;p=std::max(p,v);n+=v!=0;}
    return {s,p,n};
}
inline void compute(Vector& x,const I *B,const I *xg,const I *entry){
    for(int h=0;h<3;h++){
        int q=1<<(16+4*h);I e=entry[2*h],f=entry[2*h+1];
        for(int l=0;l<4;l++){
            I v=xg[l]%q+2*e-f+(x.a[l]&(q-1))-(B[l]&(q-1));
            int t=int((v+q/2+4*q)/q)-4;
            x.y[h][l]=t; f=e;e=v-I(q)*t;
        }
    }
}
// Exact square assignment with a primal/dual test; diagonal is the previous permutation.
bool assign(int (&w)[16][16],int (&perm)[16]){
    int u[17]={},v[17]={},p[17]={},pred[17]={};
    for(int i=1;i<=16;i++){
        int best[17];std::fill_n(best,17,4*F);
        bool used[17]={};int j=0;p[j]=i;
        do{
            used[j]=true;int row=p[j],d=4*F,k=0;
            for(int a=1;a<=16;a++)if(!used[a]){
                int z=w[row-1][a-1]-u[row]-v[a];
                if(z<best[a]){best[a]=z;pred[a]=j;}
                if(best[a]<d||(best[a]==d&&p[k]&&!p[a])){d=best[a];k=a;}
            }
            if(!k||d<0||d>=F)return false;
            for(int a=0;a<=16;a++)
                if(used[a]){u[p[a]]+=d;v[a]-=d;}else best[a]-=d;
            j=k;
        }while(p[j]);
        do{int k=pred[j];p[j]=p[k];j=k;}while(j);
    }
    bool seen[16]={};
    for(int j=1;j<=16;j++){
        int i=p[j];if(i<1||i>16||seen[i-1])return false;
        seen[i-1]=true;perm[i-1]=j-1;
        if(w[i-1][j-1]>=F||u[i]+v[j]!=w[i-1][j-1])return false;
        for(int k=1;k<=16;k++)if(u[k]+v[j]>w[k-1][j-1])return false;
    }
    return true;
}
int fill(Tape& T,int r,int t,int s0,int s1,int x2,int x3,int off,
         const I *B,const I *xg,const I *entry,const uint8_t *table){
    for(int i=0;i<M;i++){
        int z=x2,w=x3;
        for(int h=0;h<3;h++){
            int v=(i>>(4*h))&15,k=off+h*4;
            z|=(v>>2)<<k;w|=(v&3)<<k;
        }
        auto& a=T.x[i].a;a[2]=z;a[3]=w;
        a[0]=(s0-s1+z+2*w)&guard::MASK;a[1]=(s1-2*z-3*w)&guard::MASK;
        std::fill_n(T.d[i].a,4,0);guard::anchor(a,T.d[i].a,r,t,table);
        T.dest[i]=i;compute(T.x[i],B,xg,entry);compute(T.d[i],B,xg,entry);
    }
    return 0;
}
bool phase(Tape& T,int h,int flags){
    int step=1<<(4*h);
    for(int c=0;c<M;c++)if(!(c&(step*15))){
        int ix[16],old[16],perm[16],val[16][16];
        for(int i=0;i<16;i++){ix[i]=c+i*step;old[i]=T.dest[ix[i]];}
        for(int i=0;i<16;i++){
            const auto& X=T.x[ix[i]];
            const auto& ref=T.d[ix[i]];
            Loss lim[3];for(int k=0;k<3;k++)lim[k]=loss(X.y[k],ref.y[k]);
            for(int j=0;j<16;j++){
                const auto& D=T.d[old[j]];
                int cost=0;
                for(int kk=0;kk<3;kk++){
                    int k=(h+kk)%3;int m=(1<<(16+4*k))-1;
                    int limw=2*m/5;
                    for(int l=0;l<4;l++)if(abs((X.a[l]&m)-(D.a[l]&m))>limw){cost=F;break;}
                    if(cost>=F)break;
                    Loss cur=loss(X.y[k],D.y[k]);
                    if(((flags&1)&&cur.ss>lim[k].ss)||((flags&2)&&(cur.pk>lim[k].pk||cur.count>lim[k].count))){cost=F;break;}
                    cost+=cur.ss;
                }
                if(i==j && cost>=F)return false;
                // Prefer to retain assignments when primary totals are equal.
                val[i][j]=cost>=F?F:cost*17+int(i!=j);
            }
        }
        if(!assign(val,perm))return false;
        for(int i=0;i<16;i++)T.dest[ix[i]]=old[perm[i]];
    }
    return true;
}
}
API int safe4(int off,int r,int t,int s0,int s1,int x2,int x3,const int64_t *B,
               const int64_t *xg,const int64_t *entry,const uint8_t *table,int flags,
               uint16_t *perm,int *out){
    using namespace cascade;
    if(off<12||off>14||x2<0||x3<0||x2>guard::MASK||x3>guard::MASK||
       ((x2|x3)&(0x333<<off))||!B||!xg||!entry||!table||!perm||!out||
       r<0||r>guard::MASK||t<0||t>guard::MASK||s0<0||s0>guard::MASK||s1<0||s1>guard::MASK)return 1;
    for(int i=0;i<6;i++){int h=1<<(15+4*(i/2));if(entry[i]<-h||entry[i]>=h)return 1;}
    std::unique_ptr<Tape> T(new(std::nothrow) Tape);
    if(!T)return 2;
    fill(*T,r,t,s0,s1,x2,x3,off,B,xg,entry,table);
    for(int h=0;h<3;h++)if(!phase(*T,h,flags))return 3;
    bool seen[M]={};
    for(int i=0;i<M;i++){
        int j=T->dest[i];if(j<0||j>=M||seen[j])return 4;
        seen[j]=true;perm[i]=uint16_t(j);
        std::copy_n(T->d[i].a,4,out+4*i);
    }
    return 0;
}