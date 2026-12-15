// 48 kHz, one channel, PCM16, exact integer Q13. Build: g++ -O3 -mavx2 -mpopcnt -static -std=c++17 -shared gate.cpp -o gate.dll
#include <immintrin.h>

#include <algorithm>
#include <stdint.h>

#include <cstdlib>
using namespace std;
using L=long long;using V=__m256i;using S=int16_t;
constexpr int H[4][12]={
{14,90,-161,272,-487,1125,7964,-838,390,-218,122,-68},
{-239,240,-424,730,-1364,3810,6388,-1641,832,-477,271,-155},
{-155,271,-477,832,-1641,6388,3810,-1364,730,-424,240,-239},
{-68,122,-218,390,-838,7964,1125,-487,272,-161,90,14}};
static inline V rd(const S*x){return _mm256_loadu_si256((const V*)x);}
static inline V v(int x){return _mm256_set1_epi32(x);}
static inline V w(int x){return _mm256_set1_epi16(x);}
static inline V abdiff(V a,V b){return _mm256_sub_epi16(_mm256_max_epi16(a,b),_mm256_min_epi16(a,b));}
static inline int hi(V a){
 __m128i b=_mm_max_epu16(_mm256_extracti128_si256(a,1),_mm256_castsi256_si128(a));
 return 65535-_mm_extract_epi16(_mm_minpos_epu16(_mm_xor_si128(b,_mm_set1_epi16(-1))),0);
}
static inline int hi32(V a){
 __m128i b=_mm_max_epi32(_mm256_extracti128_si256(a,1),_mm256_castsi256_si128(a));
 b=_mm_max_epi32(b,_mm_srli_si128(b,8));
 return _mm_cvtsi128_si32(_mm_max_epi32(b,_mm_srli_si128(b,4)));
}
struct State{
 int peak=0;L tick=0;L work=0,block=0,active=0,extra=0;
 void see(int m,L i){if(m>peak||(m==peak&&i<tick)){peak=m;tick=i;}}
};
static int dot(const S*x,int f){
 int a=0;for(int j=0;j<12;++j)a+=x[j]*H[f][11-j];return abs(a);
}
template<int f> static inline V dot8(const S*x){
 V s=v(0);
 #pragma GCC unroll 6
 for(int j=0;j<6;++j){
  unsigned u=uint16_t(H[f][11-2*j])|((unsigned)uint16_t(H[f][10-2*j])<<16);
  s=_mm256_add_epi32(s,_mm256_madd_epi16(rd(x+2*j),v((int)u)));
 }
 return _mm256_abs_epi32(s);
}
template<int group> static inline V eval8(const S*x){
 if constexpr(group==1)return _mm256_max_epi32(dot8<0>(x),dot8<3>(x));
 if constexpr(group==2)return _mm256_max_epi32(dot8<1>(x),dot8<2>(x));
 return _mm256_max_epi32(_mm256_max_epi32(dot8<0>(x),dot8<3>(x)),_mm256_max_epi32(dot8<1>(x),dot8<2>(x)));
}
// Common SIMD exact evaluator; find earliest winner within a block only if it breaks the record.
template<int group> static inline void exact(const S*x,int start,int n,State& st){
 int j=0;V m=v(0);
 for(;j+16<=n;j+=16){
  const S*y=x+start+j;
  m=_mm256_max_epi32(m,_mm256_max_epi32(eval8<group>(y),eval8<group>(y+1)));
 }
 st.work+=L(n)*(group==3?4:2);
 int best=hi32(m);
 if(j&&best>st.peak){
  for(int k=0;k<j;k+=16){
   const S*y=x+start+k;
   unsigned a=_mm256_movemask_ps(_mm256_castsi256_ps(_mm256_cmpeq_epi32(eval8<group>(y),v(best))));
   unsigned b=_mm256_movemask_ps(_mm256_castsi256_ps(_mm256_cmpeq_epi32(eval8<group>(y+1),v(best))));
   if(a|b){
    int t=min(a?__builtin_ctz(a)*2:16,b?__builtin_ctz(b)*2+1:16);
    for(int p=0;p<4;p++)if((group==3||((p==1||p==2)?2:1)==group)&&dot(y+t,p)==best){st.see(best,(L(start)+k+t)*4+p);break;}
    break;
   }
  }
 }
 for(;j<n;j++)for(int p=0;p<4;p++)if(group==3||((p==1||p==2)?2:1)==group)st.see(dot(x+start+j,p),(L(start)+j)*4+p);
}
// Adjacent output frames belong to a single dominant input position.
// j owns phases 2/3 of window j-1 and phases 0/1 of window j.
// The two added endpoint pairs have all-zero support.
template<int g> static inline V pair8(const S*x){
 if constexpr(g==1)return _mm256_max_epi32(dot8<3>(x-1),dot8<0>(x));
 if constexpr(g==2)return _mm256_max_epi32(dot8<2>(x-1),dot8<1>(x));
 return _mm256_max_epi32(_mm256_max_epi32(dot8<3>(x-1),dot8<0>(x)),_mm256_max_epi32(dot8<2>(x-1),dot8<1>(x)));
}
template<int g> static inline void one(const S*x,int j,State&st){
 int ans=st.peak;L t=st.tick;
 #pragma GCC unroll 4
 for(int f=2;f<=5;f++){
  int p=f&3;
  if(g==3||((p==1||p==2)?2:1)==g){
   int score=dot(x+j-(f<4),p);
   if(score>ans){ans=score;t=4LL*j+f-4;}
  }
 }
 st.peak=ans;st.tick=t;st.work+=g==3?4:2;
}
template<int g> static inline void dense(const S*x,int a,int n,State&st){
 int j=0;V m=v(0);
 for(;j+16<=n;j+=16){
  const S*y=x+a+j;m=_mm256_max_epi32(m,_mm256_max_epi32(pair8<g>(y),pair8<g>(y+1)));
 }
 st.work+=L(j)*(g==3?4:2);
 int best=hi32(m);
 if(j&&best>st.peak){
  for(int k=0;k<j;k+=16){
   const S*y=x+a+k;
   unsigned b=_mm256_movemask_ps(_mm256_castsi256_ps(_mm256_cmpeq_epi32(pair8<g>(y),v(best))));
   unsigned c=_mm256_movemask_ps(_mm256_castsi256_ps(_mm256_cmpeq_epi32(pair8<g>(y+1),v(best))));
   if(b|c){
    int t=min(b?__builtin_ctz(b)*2:16,c?__builtin_ctz(c)*2+1:16);
    one<g>(x,a+k+t,st);st.work-=g==3?4:2;break;
   }
  }
 }
 for(;j<n;j++)one<g>(x,a+j,st);
}
static inline void choose(int g,const S*x,int a,int n,State&st){
 if(g==3)dense<3>(x,a,n,st);else if(g==2)dense<2>(x,a,n,st);else if(g==1)dense<1>(x,a,n,st);
}
// For centre magnitude z, phase p cannot beat P unless z exceeds the cutoff.
// Select the exact active facet by evaluating the value at the (shared) breakpoints.
// -1 means "must examine even zero"; M means "all excluded".
static inline int quotient(int x,int a){return x<0?-1:x/a;}
template<int mode> static inline void limit(int M,int D,int P,int&t0,int&t1){
 int b0=8205*M+1772*D,b1=7971*M+4300*D;
 if constexpr(mode==9){t0=quotient(P-2639*D,8205);t1=quotient(P-7053*D,7971);return;}
 if constexpr(mode==6){
  t0=quotient(P-3785*M,7964);t1=quotient(P-10183*M,6388);return;
 }
 int a0=quotient(P-853*M-1772*D,7352);
 int a1=quotient(P-2753*M-4300*D,5218);
 if constexpr(mode==4||mode==10){t0=a0;t1=a1;return;}
 int N=min(M,32767);
 if(D<=N){
  t0=P>=b0-7352*D?a0:((M>=2*D&&P<8205*(M-2*D)+2639*D)?quotient(P-2639*D,8205):quotient(P-14*M-2611*D,8191));
  t1=P>=b1-5218*D?a1:quotient(P-7053*D,7971);
 }else{
  int z=D-N;
  t0=P>=7352*z+853*M+1772*D?a0:quotient(P-853*M-612*N-1160*D,7964);
  t1=P>=5218*z+2753*M+4300*D?a1:quotient(P-2753*M-1170*N-3130*D,6388);
 }
}
extern "C" __declspec(dllexport) int inverse(int M,int D,int P,int*dest){
 if(!dest||M<0||M>32768||D<0||D>min(2*M,65535)||P<0||P>600000000)return -1;
 int a,b;limit<5>(M,D,P,a,b);dest[0]=min(M,a);dest[1]=min(M,b);return 0;
}
static inline void grouped(const S*x,int a,int n,int g,State&st){
 if(g==3)exact<3>(x,a,n,st);else if(g==1)exact<1>(x,a,n,st);else if(g==2)exact<2>(x,a,n,st);
}
static inline void sparse(const S*x,int j,int g,State&st){
 if(g==3)one<3>(x,j,st);else if(g==2)one<2>(x,j,st);else if(g==1)one<1>(x,j,st);
}
template<int mode> static inline void segment(const S*x,int a,int n,State&st){
 // Modes 0-3 group ordinary output windows. Others group inverse owners.
 st.block++;
 if constexpr(mode==0){exact<3>(x,a,n,st);return;}
 constexpr bool own=mode>=4;
 if(n<16){if(own)dense<3>(x,a,n,st);else exact<3>(x,a,n,st);return;}
 V m=v(0),r=v(0),lo=w(32767),mx=w(-32768);
 // No extra sample from another block enters D: overlap the final load on the right.
 const int start=a-int(own),len=n+11+int(own);
 int j=0;
 for(;j<len-16;j+=16){
  V b=rd(x+start+j);
  if constexpr(mode==2){lo=_mm256_min_epi16(lo,b);mx=_mm256_max_epi16(mx,b);}
  else m=_mm256_max_epu16(m,_mm256_abs_epi16(b));
  if constexpr(mode>=3)r=_mm256_max_epu16(r,abdiff(b,rd(x+start+j+1)));
 }
 V b=rd(x+start+len-16);
 if constexpr(mode==2){lo=_mm256_min_epi16(lo,b);mx=_mm256_max_epi16(mx,b);}
 else m=_mm256_max_epu16(m,_mm256_abs_epi16(b));
 if constexpr(mode>=3)r=_mm256_max_epu16(r,abdiff(b,rd(x+start+len-17)));
 int M=hi(m),D=hi(r);
 if constexpr(mode==1)D=2*M;
 if constexpr(mode==2){
  int l=32767-hi(_mm256_xor_si256(lo,w(32767))),h=hi(_mm256_xor_si256(mx,w(-32768)))-32768;
  M=max(-l,h);D=h-l;
 }
 int p=st.peak;
 int g=(8205*M+1772*D>p)+2*(7971*M+4300*D>p);
 if(!g)return;
 st.active++;
 if constexpr(!own){grouped(x,a,n,g,st);return;}
 if constexpr(mode==7){choose(g,x,a,n,st);return;}
 int t0,t1;limit<mode>(M,D,p,t0,t1);
 if(!(g&1))t0=M;
 if(!(g&2))t1=M;
  // Both phase-pair masks are threshold tests of the SAME unsigned magnitude.
 // Use one union test, then evaluate the tighter cutoff only for active tiles.
 int inner=min(t0,t1),outer=max(t0,t1);
 if(inner<0 && mode!=8 && mode!=10){choose(g,x,a,n,st);return;}
 if constexpr(mode==5||mode==4||mode==6||mode==9||mode==11||mode==12){
  V threshold=w(inner),tight=w(outer);
  int first=t0<=t1?1:2;
  int j=0;
  for(;j+16<=n;j+=16){
   V z=_mm256_abs_epi16(rd(x+a+j+5));
   V lower=_mm256_subs_epu16(z,threshold);
   if(_mm256_testz_si256(lower,lower))continue;
   V upper=_mm256_subs_epu16(z,tight);
   int g2=_mm256_testz_si256(upper,upper)?first:3;
   choose(g2,x,a+j,16,st);
  }
  if(j<n)choose(g,x,a+j,n-j,st);
  return;
 }
 int low=min(t0,t1);
 if(low<0&&mode!=8&&mode!=10){choose(g,x,a,n,st);return;}
 V bias=w(-32768),u=w((min(t0,32768))^32768),v1=w((min(t1,32768))^32768);
 j=0;
 for(;j+16<=n;j+=16){
  V z=_mm256_xor_si256(_mm256_abs_epi16(rd(x+a+j+5)),bias);
  V pass0=_mm256_cmpgt_epi16(z,u),pass1=_mm256_cmpgt_epi16(z,v1);
  unsigned x0=t0<0?0x55555555u:(unsigned)_mm256_movemask_epi8(pass0)&0x55555555u;
  unsigned x1=t1<0?0x55555555u:(unsigned)_mm256_movemask_epi8(pass1)&0x55555555u;
  unsigned msk=x0|x1;
  if(!msk)continue;
  if constexpr(mode!=8&&mode!=10){
   if(__builtin_popcount(msk)>1){choose((x0!=0)+2*(x1!=0),x,a+j,16,st);continue;}
  }
  while(msk){
   int k=__builtin_ctz(msk);
   int group=((x0>>k)&1)+2*((x1>>k)&1);
   sparse(x,a+j+k/2,group,st);
   msk&=msk-1;
  }
 }
 for(;j<n;++j){
  int z=abs(int(x[a+j+5]));
  sparse(x,a+j,(z>t0)+2*(z>t1),st);
 }
}
extern "C" __declspec(dllexport) int scan(const S*data,int ns,int b,int mode,int bin,L*res,int cap){
 if(!data||!res||ns<1||ns>500000000||b<16||b>4096||mode<0||mode>12||bin<0||bin>500000011)return -1;
 int n=ns+11;
 if(!bin)bin=n;
 int rows=1+(n-1)/bin;
 if(cap<rows)return -2;
 // Handle the two ends separately, without any requirement for caller-supplied guard memory.
 S ends[2][4120];
 for(int i=0,a=0;a<n;a+=bin,i++){
  int len=min(n-a,bin);State s;s.tick=4LL*a;
  // block segmentation over physical bins; x=window origin, first 11 history samples are zero.
  auto step=[&](int j,int count,int mode0){
   const int left=j-11-(mode0>=4),right=j+count;
   const S*ptr=nullptr;
   if(left<0||right>ns){
    S*buf=ends[left<0?0:1];
    int off=11+(mode0>=4);
    for(int k=-off;k<count;k++){int p=j+k;buf[off+k]=p>=0&&p<ns?data[p]:0;}
    ptr=buf+(mode0>=4);
   }else ptr=data+(j-11);
   State r=s;r.tick=0;
   #define GO(k) case k:segment<k>(ptr,0,count,r);break
   switch(mode0){GO(0);GO(1);GO(2);GO(3);GO(4);GO(5);GO(6);GO(7);GO(8);GO(9);GO(10);GO(11);GO(12);}
   #undef GO
   if(r.peak>s.peak)s.tick=4LL*j+r.tick;
   s.peak=r.peak;s.work=r.work;s.block=r.block;s.active=r.active;
  };
  auto edge=[&](int j,int f){
   int q=0;for(int k=0;k<12;k++)if(0<=j-k&&j-k<ns)q+=data[j-k]*H[f][k];
   s.see(abs(q),4LL*j+f);s.work++;
  };
  if(mode>=4){edge(a,0);edge(a,1);}
  for(int j=mode>=4?1:0;j<len;j+=b)step(a+j,min(b,len-j),mode);
  if(mode>=4){edge(a+len-1,2);edge(a+len-1,3);}
  L*z=res+6LL*i;z[0]=s.peak;z[1]=s.tick;z[2]=s.work;z[3]=s.block;z[4]=s.active;z[5]=0;
 }
 return rows;
}// Portable integer path, an independently scheduled direct filter, no SIMD intrinsics.
static int Sgate(int which,int g,int M,int D,int P){
 auto f=[&](int slope,int cost){return quotient(P-cost,slope);};
 int A=g?f(5218,2753*M+4300*D):f(7352,853*M+1772*D);
 int B=g?f(7971,7053*D):f(8205,2639*D);
 int C=g?f(6388,10183*M):f(7964,3785*M);
 if(which==4)return A;
 if(which==6)return C;
 if(which==9)return B;
 if(which==10)return max(B,C);
 if(which==11||which==15||which==20)return max(A,B);
 if(which==16)return C;
 if(which==19)return B;
 if(which==18)return -1;
 int a,b;limit<5>(M,D,P,a,b);return g?b:a;
}
extern "C" __declspec(dllexport) int portable(const S*x,int ns,int B,int mode,int bin,L*res,int cap){
 if(!x||!res||ns<1||ns>500000000||B<16||B>4096||mode<0||mode>20||bin<0||bin>500000011)return -1;
 int n=ns+11;
 if(!bin)bin=n;
 int rows=1+(n-1)/bin;
 if(cap<rows)return -2;
 auto at=[&](int k)->int{return k>=0&&k<ns?int(x[k]):0;};
 for(int i=0,a=0;a<n;a+=bin,i++){
  int stop=min(n,a+bin),p=0;L tick=4LL*a,work=0,blocks=0,active=0,tags=0;
  auto test=[&](int t,int f){
   int y=0;
   if(t>=11&&t<ns)y=dot(x+t-11,f);
   else{for(int k=0;k<12;k++)y+=H[f][k]*at(t-k);y=abs(y);}
   ++work;
   if(y>p){p=y;tick=4LL*t+f;}
  };
  test(a,0);test(a,1);
  for(int j=a+1;j<stop;j+=B){
   ++blocks;int end=min(stop,j+B),M=0,D=0,mn=0,mx=0;
   if(mode){
    int last=at(j-12);mn=mx=last;
    for(int k=j-12;k<end;++k){
     int q=at(k);
     if(mode==2){mn=min(mn,q);mx=max(mx,q);}
     else{M=max(M,abs(q));if(mode>=3)D=max(D,abs(q-last));}
     last=q;
    }
    if(mode==2){M=max(-mn,mx);D=mx-mn;}else if(mode==1)D=2*M;
   }
   int t0=-1,t1=-1;
   if(mode){
    bool z0=8205*M+1772*D<=p,z1=7971*M+4300*D<=p;
    if(z0&&z1)continue;
    if(mode>=4 && mode!=7){t0=Sgate(mode,0,M,D,p);t1=Sgate(mode,1,M,D,p);}
    if(z0)t0=M;
    if(z1)t1=M;
   }
   ++active;
   int low=min(t0,t1);
   for(int t=j;t<end;t++){
    int z=abs(at(t-6));
    if(z<=low)continue;
    ++tags;
    if(mode<=11){
     if(z>t1)test(t-1,2);
     if(z>t0){test(t-1,3);test(t,0);}
     if(z>t1)test(t,1);
    }else{
     // The admissible signed intervals are mirrored at the same raw sample.
     const int mid=at(t-6),u=at(t-7),v=at(t-5),diff=u-v;
     const int y=7964*mid+853*u-612*v; // earlier phase 3: convolution with h0 reflected around mid
     const int r=6388*mid+2753*u-1170*v;
     int d=D;
     if(mode==13||mode==14){
      // Exclude both edges incident on the observed centre, from both arms.
      int dl=0,dr=0;
      for(int k=1;k<=5;k++){
       dl=max(dl,abs(at(t-6-k)-at(t-7-k)));
       dr=max(dr,abs(at(t-6+k)-at(t-5+k)));
      }
      d=max(dl,dr);
     }
     if(mode==16){
      // Conventional three raw terms and an L1 bound on the discarded taps.
      int y0=7964*mid+1125*u-838*v,y1=6388*mid+3810*u-1641*v;
      auto pass=[&](int val,int err){return abs(val)+err>p;};
      if(z>t1&&pass(y1,4732*M))test(t-1,2);
      if(z>t0&&pass(y0,1822*M))test(t-1,3);
      if(z>t0&&pass(y0-1963*diff,1822*M))test(t,0);
      if(z>t1&&pass(y1-5451*diff,4732*M))test(t,1);
     }else if(mode==17||mode==18||mode==19||mode==20){
      // Three fixed samples. Tighten each signed arm independently. Exchanging
      // direction reuses the same two signed edge corrections.
      int N=min(32767,M);
      auto permit=[&](int original,int a,int b,int band){
       int cost=band?3130*D:1174*D;
       if(abs(original)+cost<=p)return false;
       auto pos=[&](int base,int left,int right,int top,int bottom){
        if(base+cost<=p)return false;
        int l=max(0,D-bottom-left),r=max(0,right+D-top);
        int debit=band?1057*l+471*r:272*l+14*max(0,left+l+D-top)+226*r;
        return base+cost-debit>p;
       };
       return pos(original,a,b,N,M)||pos(-original,-a,-b,M,N);
      };
      if(z>t1&&permit(r,u,v,1))test(t-1,2);
      if(z>t0&&permit(y,u,v,0))test(t-1,3);
      if(z>t0&&permit(y-1465*diff,v,u,0))test(t,0);
      if(z>t1&&permit(r-3923*diff,v,u,1))test(t,1);
     }else if(mode==14){
       int bound=15928*mid+241*(u+v);
       int bound1=12776*mid+1583*(u+v);
       bool outer=z>t1&&abs(bound1)+3923*abs(diff)+6260*d>2*p;
       bool inner=z>t0&&abs(bound)+1465*abs(diff)+2348*d>2*p;
       if(outer)test(t-1,2);
       if(inner){test(t-1,3);test(t,0);}
       if(outer)test(t,1);
     }else{
       int x0=1174*d,x1=3130*d;
       if(z>t1&&abs(r)+x1>p)test(t-1,2);
       if(z>t0&&abs(y)+x0>p)test(t-1,3);
       if(z>t0&&abs(y-1465*diff)+x0>p)test(t,0);
       if(z>t1&&abs(r-3923*diff)+x1>p)test(t,1);
     }
    }
   }
  }
  test(stop-1,2);test(stop-1,3);
  L*q=res+6LL*i;q[0]=p;q[1]=tick;q[2]=work;q[3]=blocks;q[4]=active;q[5]=tags;
 }
 return rows;
}