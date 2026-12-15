// Two references: local restart from the cache entry; ordinary continuous playback.
// For one query the full block is computed. Compile this file alone.
#include "cascade.cpp"
namespace dual {
using namespace cascade;
bool phase(Tape& T, const Vector *ref2,int h){
    int step=1<<(4*h);
    for(int c=0;c<M;c++)if(!(c&(step*15))){
        int ix[16],old[16],perm[16],val[16][16];
        for(int i=0;i<16;i++){ix[i]=c+i*step;old[i]=T.dest[ix[i]];}
        for(int i=0;i<16;i++){
            const auto& X=T.x[ix[i]];
            const auto& ref=T.d[ix[i]];
            Loss lim[3],b2[3];
            for(int k=0;k<3;k++){
                lim[k]=loss(X.y[k],ref.y[k]);
                b2[k]=loss(ref2[ix[i]].y[k],ref.y[k]);
            }
            for(int j=0;j<16;j++){
                const auto& D=T.d[old[j]];
                int cost=0;
                for(int kk=0;kk<3;kk++){
                    int k=(h+kk)%3;int m=(1<<(16+4*k))-1;
                    int limw=2*m/5;
                    for(int l=0;l<4;l++)if(abs((X.a[l]&m)-(D.a[l]&m))>limw){cost=F;break;}
                    if(cost>=F)break;
                    Loss cur=loss(X.y[k],D.y[k]);
                    if(cur.ss>lim[k].ss||cur.pk>lim[k].pk||cur.count>lim[k].count){cost=F;break;}
                    Loss other=loss(ref2[ix[i]].y[k],D.y[k]);
                    if(other.ss>b2[k].ss||other.pk>b2[k].pk||other.count>b2[k].count){cost=F;break;}
                    cost+=cur.ss+other.ss;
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
API int dual4(int off,int r,int t,int s0,int s1,int x2,int x3,const int64_t *B,
               const int64_t *xg,const int64_t *entry,const uint8_t *table,const int64_t *prev,
               uint16_t *perm,int *out){
    using namespace cascade;
    if(!prev||off<12||off>14||x2<0||x3<0||x2>guard::MASK||x3>guard::MASK||
       ((x2|x3)&(0x333<<off))||!B||!xg||!entry||!table||!perm||!out||
       r<0||r>guard::MASK||t<0||t>guard::MASK||s0<0||s0>guard::MASK||s1<0||s1>guard::MASK)return 1;
    for(int i=0;i<6;i++){int h=1<<(15+4*(i/2));if(entry[i]<-h||entry[i]>=h||prev[i]<-h||prev[i]>=h)return 1;}
    std::unique_ptr<Tape> T(new(std::nothrow) Tape);
    if(!T)return 2;
    fill(*T,r,t,s0,s1,x2,x3,off,B,xg,entry,table);
    std::unique_ptr<Vector[]> ref2(new(std::nothrow) Vector[M]);
    if(!ref2)return 2;
    for(int i=0;i<M;i++){
        std::copy_n(T->x[i].a,4,ref2[i].a);
        compute(ref2[i],B,xg,prev);
    }
    for(int h=0;h<3;h++)if(!dual::phase(*T,ref2.get(),h))return 3;
    bool seen[M]={};
    for(int i=0;i<M;i++){
        int j=T->dest[i];if(j<0||j>=M||seen[j])return 4;
        seen[j]=true;perm[i]=uint16_t(j);
        std::copy_n(T->d[i].a,4,out+4*i);
    }
    return 0;
}