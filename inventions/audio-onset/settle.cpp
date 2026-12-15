// Modes 23-32 settle only the champion tiles before the rest. A zero grade uses -1 for the moving index.
// Build with the same options as gate.cpp, using only its inline kernels for the rolling path.
#include "gate.cpp"
#include <vector>
#include <deque>
#include <limits>
using K=uint64_t;
static K pack(int score,int at){return K(score)<<32|uint32_t(~at);}
static int grade(K x){return int(x>>32);}
static int stamp(K x){return int(~uint32_t(x));}
struct Run{int end; K val;};
struct Emitter {
 int W,last,done=-1;
 vector<Run> out;
 vector<K> q;
 size_t h=0;
 Emitter(int w,int n):W(w),last(n-w){q.reserve(256);}
 inline void send(int to){
  to=min(to,last); if(to<=done)return;
  K y=h<q.size()?q[h]:0;
  if(!out.empty()&&out.back().val==y)out.back().end=to;
  else out.push_back({to,y});
  done=to;
 }
 inline void take(K k){
  if(!grade(k))return; // the first winner of an all-zero window is its start
  int s=stamp(k)-W+1;
  while(h<q.size()&&stamp(q[h])<s){send(stamp(q[h]));++h;}
  if(h==q.size()||q[h]<k)send(s-1);
  while(h<q.size()&&q.back()<k)q.pop_back();
  if(h>256&&h*2>=q.size()){q.erase(q.begin(),q.begin()+h);h=0;}
  q.push_back(k);
 }
 void finish(){
  while(h<q.size()){send(stamp(q[h]));++h;}
  send(last);
 }
};
// Sparse reverse pass over champion runs; no array at the oversampled rate.
struct Floor {
 const vector<Run>& seq;
 size_t j=0;deque<size_t> mq;
 K at(int l,int r){
  while(j<seq.size()&&(j==0||seq[j-1].end<r)){
   while(!mq.empty()&&seq[mq.back()].val>=seq[j].val)mq.pop_back();
   mq.push_back(j++);
  }
  while(!mq.empty()&&seq[mq.front()].end<l)mq.pop_front();
  return seq[mq.front()].val;
 }
};
struct Tile {int a,n,M,D;K cut=0;};
static inline Tile measure(const S*x,int a,int n){
 V top=v(0),d=v(0);
 int j=a-1,e=a+n+11;
 for(;j+16<e;j+=16){
  V z=rd(x+j);top=_mm256_max_epu16(top,_mm256_abs_epi16(z));
  d=_mm256_max_epu16(d,abdiff(z,rd(x+j+1)));
 }
 int M=hi(top),D=hi(d);
 for(;j<e;++j){M=max(M,abs(int(x[j])));if(j+1<e)D=max(D,abs(x[j]-x[j+1]));}
 return {a,n,M,D};
}
// Scan only the winning tile for a witness. Its central sample receives both near phases.
static inline int findpeak(const S*x,Tile b){
 int u=b.a-1,e=b.a+b.n+11;
 V m=w(b.M);
 for(;u+16<=e;u+=16){
  unsigned d=_mm256_movemask_epi8(_mm256_cmpeq_epi16(_mm256_abs_epi16(rd(x+u)),m));
  if(d)return __builtin_ctz(d)/2+u;
 }
 while(u<e&&abs(int(x[u]))!=b.M)u++;
 return u;
}
struct Runner{
 const S*x;Emitter &dst;
 L dots=0,offered=0,skipped=0;
 int left=-1,right=-1;
 vector<K> rightQ;
 template<bool ya,bool rev> inline void push(K k){
  if constexpr(ya){
   if(grade(k)<=left&&grade(k)<right)return;
   if constexpr(rev){right=max(right,grade(k));rightQ.push_back(k);}
   else left=max(left,grade(k));
  }
  if constexpr(!rev)dst.take(k);
  ++offered;
 }
 // For a packed key to survive, its grade must exceed P (ties may be admitted).
 template<bool ya,bool rev> inline void part(int a,int n,int g,int P){
  if(!g)return;
  dots+=n*(g==3?4:2);
  if(n==16){
   const S*y=x+a;
   V z0=v(0),z1=v(0),z2=v(0),z3=v(0),t0=v(0),t1=v(0),t2=v(0),t3=v(0);
   if(g&1){z1=dot8<3>(y-1);t1=dot8<3>(y);z2=dot8<0>(y);t2=dot8<0>(y+1);}
   if(g&2){z0=dot8<2>(y-1);t0=dot8<2>(y);z3=dot8<1>(y);t3=dot8<1>(y+1);}
   auto m=[](V a,V b,V c,V d){return _mm256_max_epi32(_mm256_max_epi32(a,b),_mm256_max_epi32(c,d));};
   int pp=ya?min(left,right-1):P;
   V l=_mm256_cmpgt_epi32(m(z0,z1,z2,z3),v(pp)),r=_mm256_cmpgt_epi32(m(t0,t1,t2,t3),v(pp));
   if(_mm256_testz_si256(_mm256_or_si256(l,r),_mm256_or_si256(l,r)))return;
   unsigned bits=_mm256_movemask_epi8(_mm256_blend_epi16(l,r,0xaa))&0x55555555u;
   alignas(32) int val[4][2][8];
   auto put=[&](int ix,V b,V c){_mm256_store_si256((V*)val[ix][0],b);_mm256_store_si256((V*)val[ix][1],c);};
   put(0,z0,t0);put(1,z1,t1);put(2,z2,t2);put(3,z3,t3);
   while(bits){
    int j=(rev?31-__builtin_clz(bits):__builtin_ctz(bits))/2;
    bits^=1u<<(2*j);
    for(int s=0;s<4;s++){
     int f=rev?3-s:s;
     int z=val[f][j&1][j>>1];if(z>pp)push<ya,rev>(pack(z,4*(a+j)-2+f));
    }
   }
  }else{
   for(int u=0;u<n;u++)for(int s=0;s<4;s++){
    int j=a+(rev?n-1-u:u),f=rev?3-s:s;
    if(!(g&((f==0||f==3)?2:1)))continue;
    int z=dot(x+j-(f<2),(f+2)&3);
    if(z>P)push<ya,rev>(pack(z,4*j-2+f));
   }
  }
 }
 // One dominant centre. The two exterior arms swap between reflected phases.
 inline void one3(int j,int P,int M,int D,int t0,int t1){
  int t=x[j+5],a=x[j+4],b=x[j+6],N=min(M,32767),dif=a-b;
  int c0=7964*t+853*a-612*b,c1=6388*t+2753*a-1170*b;
  auto gate=[&](int f,int q,int l,int r,bool band){
   int cost=band?3130*D:1174*D;
   if(abs(q)+cost<=P)return;
   auto pos=[&](int z,int left,int right,int U,int B){
    if(z+cost<=P)return false;
    int b=max(0,D-B-left),k=max(0,right+D-U);
    int h=band?1057*b+471*k:272*b+14*max(0,left+b+D-U)+226*k;
    return z+cost-h>P;
   };
   if(!pos(q,l,r,N,M)&&!pos(-q,-l,-r,M,N))return;
   ++dots;int z=dot(x+j-(f<2),(f+2)&3);
   if(z>P)push<false,false>(pack(z,4*j-2+f));
  };
  if(abs(t)>t1)gate(0,c1,a,b,true);
  if(abs(t)>t0){gate(1,c0,a,b,false);gate(2,c0-1465*dif,b,a,false);}
  if(abs(t)>t1)gate(3,c1-3923*dif,b,a,true);
 }
 template<bool ya,bool rev> inline void block(const Tile& b,int mode){
  int M=b.M,D=b.D,P=ya?min(left,right-1):max(0,b.cut?grade(b.cut)-(b.a*4-2<=stamp(b.cut)):0);
  int g=(8205*M+1772*D>P)+2*(7971*M+4300*D>P);
  if(mode==0||mode==1)g=3;
  if(!g){++skipped;return;}
  int t0=-1,t1=-1;
  bool level=mode==4||mode==5||mode==6||mode==8||mode==9;
  if(level){limit<5>(M,D,max(0,P),t0,t1);if(P<0)t0=t1=-1;if(!(g&1))t0=M;if(!(g&2))t1=M;}
  int low=min(t0,t1),high=max(t0,t1);
  for(int k=0;k<b.n;k+=16){
   int n=min(16,b.n-k);
   int j=b.a+(rev?b.n-k-n:k);
   int keep=g;
   if constexpr(!ya){
    if(mode==6||mode==9){
     for(int i=j;i<j+n;i++)if(abs(int(x[i+5]))>low)one3(i,P,M,D,t0,t1);
     continue;
    }
   }
   if(n==16&&low>=0){
    V z=_mm256_abs_epi16(rd(x+j+5));
    V mark=_mm256_subs_epu16(z,w(low));
    if(_mm256_testz_si256(mark,mark))continue;
    if constexpr(!ya){
     if(mode==5||mode==8){
      unsigned flags=~(unsigned)_mm256_movemask_epi8(_mm256_cmpeq_epi16(mark,v(0)))&0x55555555u;
      if(__builtin_popcount(flags)<=2){
       while(flags){one3(j+__builtin_ctz(flags)/2,P,M,D,t0,t1);flags&=flags-1;}
       continue;
      }
     }
    }
    V more=_mm256_subs_epu16(z,w(min(65535,high)));
    if(_mm256_testz_si256(more,more))keep=t0<=t1?1:2;
   }
   part<ya,rev>(j,n,keep,P);
  }
 }
};
// A paired witness gives a lower bound on max(|phase3|,|phase0|) without evaluating either.
static inline int witness(int t,int a,int b,int M,int D,bool joint){
 int m=min(32767,M);
 auto bound=[&](int s,int U,int N){
  int x=t*s,u=a*s,v=b*s;
  auto lower=[&](int p,int q){
   // -F0 of the opposite polarity = exact minimum for one signed phase.
   int l=max(0,D-U+p),r=max(0,-q+D-N);
   return 7964*x+853*p-612*q-1174*D+272*l+14*max(0,-p+l+D-N)+226*r;
  };
  int z=max(lower(u,v),lower(v,u));
  if(joint){
   auto arm=[&](int k){
    int l=min(U,k+D);
    return 287*k-46*l-104*D+14*max(0,2*D-N-l);
   };
   int cert=15928*x+arm(u)+arm(v);
   if(cert>0)z=max(z,(cert+1)/2);
  }
  return z;
 };
 return max(0,max(bound(1,m,M),bound(-1,M,m)));
}
extern "C" __declspec(dllexport) int jointBound(int t,int a,int b,int M,int D,int joint){
 if(M<0||M>32768||D<0||D>min(65535,2*M)||a< -M||b< -M||t< -M||max(t,max(a,b))>min(M,32767)||abs(t-a)>D||abs(t-b)>D)return -1;
 return witness(t,a,b,M,D,joint);
}
// 11/12 independent/joint hidden anchor hybrid; 13/14 joint/independent T3; 15/16 joint/independent SIMD;
// 17/18 exact single, 19/20 exact signed sum, 21/22 loose bound. Odd hybrid, even T3 for 17..22.
// mode 0 full, 1 two-ended, 2 two-ended with MD, 3..6 sparse guards MD / C7 / hybrid / T3,
// 7..9 fixed-position guards MD / hybrid / T3, 10 two-ended with C7.
extern "C" __declspec(dllexport) int settle(const S*data,int ns,int width,int size,int group,int mode,L*result,int cap,L*stats){
 if(!data||!result||!stats||ns<1||ns>500000000||width<1||width>500000011||size<16||size>4096||group<1||group>8192||mode<0||mode>32||cap<1)return -1;
 bool repay=mode>=23;
 if(repay){const int base[]={12,13,11,14,21,22,19,20,15,16};mode=base[mode-23];}
 L early=0,live=0;
 int n=ns+11,N=n*4,W=4*min(width,n);
 vector<S> store(ns+22,0);
 copy(data,data+ns,store.data()+11);
 const S*x=store.data();
 bool virt=(mode>=11&&mode<=16)||mode>=19;
 Emitter out(W,N),seeds(W-int(virt),N-int(virt));
 Runner r{x,out};
 out.take(pack(dot(x,0),0));out.take(pack(dot(x,1),1));r.dots+=2;
 const bool ya=mode==1||mode==2||mode==10;
 L tiles=0,pilots=0;
 if(ya||!mode){
  for(int lo=1;lo<n;){
   int hi=ya?min(n,lo+width):n,stop=hi;
   r.left=0;r.right=1;
   r.rightQ.clear();
   while(lo<hi){
    bool fwd=!ya||r.left<r.right;
    int len=min(size,hi-lo),j=fwd?lo:hi-len;
    Tile b=mode<2?Tile{j,len,0,0}:measure(x,j,len);
    if(ya){
     if(fwd)r.block<true,false>(b,mode==10?4:mode);
     else r.block<true,true>(b,mode==10?4:mode);
    }else r.block<false,false>(b,0);
    if(fwd)lo+=len;else hi-=len;
    tiles++;
   }
   for(auto it=r.rightQ.rbegin();it!=r.rightQ.rend();++it)out.take(*it);
   lo=stop;
  }
 }else{
  vector<Tile> bs;
  bs.reserve((n+size-1)/size);
  for(int j=1;j<n;j+=size)bs.push_back(measure(x,j,min(size,n-j)));
  tiles=bs.size();
  for(int i=0;i<tiles;i+=group){
   int end=min<int>(i+group,tiles),a=bs[i].a,b=bs[end-1].a+bs[end-1].n-1;
   int j;
   if(mode>=7&&mode<=9)j=(a+b)/2;
   else{
    int m=i;
    for(int t=i+1;t<end;t++)if(bs[t].M>bs[m].M)m=t;
    j=min(b,max(a,findpeak(x,bs[m])-5));
    if(virt){
     const Tile &w=bs[m];
     j=clamp(j,w.a,w.a+w.n-1);
     int bound=witness(x[j+5],x[j+4],x[j+6],w.M,w.D,mode==12||mode==13||mode==15);
     // Support [4*j-1,4*j]. W-1 and N-1 keep the last legal start unchanged.
     if(mode==19||mode==20){
      int coeff[]={287,-97,54,-39,22,14};
      int z=15928*x[j+5];
      for(int u=1;u<=6;u++)z+=coeff[u-1]*(x[j+5-u]+x[j+5+u]);
      bound=(abs(z)+1)/2;
     }else if(mode>=21){
      int low=witness(x[j+5],x[j+4],x[j+6],w.M,w.D,false);
      bound=max(low,(abs(15928*x[j+5]+241*(x[j+4]+x[j+6]))-300*w.D+1)/2);
     }
     seeds.take(pack(bound,4*j-1));
     continue;
    }
   }
   if(mode==17||mode==18){
    seeds.take(pack(dot(x+j,0),4*j));
    ++pilots;continue;
   }
   int x1=dot(x+j-1,3),x2=dot(x+j,0);
   seeds.take(pack(max(x1,x2),4*j-(x1>=x2)));
   pilots+=2;
  }
  seeds.finish();
  Floor floor{seeds.out};
  int strategy=mode<11?mode:mode<=12?5:mode<=14?6:mode<=16?4:(mode&1)?5:6;
  auto value=[&](Floor &f,const Tile&b,bool pair){
   int l=max(0,4*b.a-2-W+1),h=min(N-W,4*(b.a+b.n)-3);
   K z=f.at(l,h);
   return pair&&z?pack(grade(z),stamp(z)+1):z;
  };
  if(!repay){
   for(auto &b:bs){
    b.cut=value(floor,b,virt);
    r.block<false,false>(b,strategy);
   }
  }else{
   // Only the tiles that underwrite a winning interval are settled early.
   // Do not inject a provisional amplitude or its fictitious timestamp into the output.
   Emitter exact(W,N);
   Runner front{x,exact};
   int lastTile=-1;
   for(const auto &u:seeds.out){
    if(!u.val)continue;
    int idx=((stamp(u.val)+1)/4-1)/size;
    if(idx==lastTile)continue;
    lastTile=idx;
    Tile &b=bs[idx];
    b.cut=value(floor,b,true);
    front.block<false,false>(b,strategy);
    b.cut=~K(0);++live;
   }
   exact.finish();
   early=front.dots;
   r.dots+=early;r.offered+=front.offered;r.skipped+=front.skipped;
   Floor strong{exact.out};
   size_t q=0;
   for(auto &b:bs){
    if(b.cut==~K(0)){
     int stop=4*(b.a+b.n)-2;
     while(q<exact.out.size()){
      K k=exact.out[q].val;
      if(k&&stamp(k)>=stop)break;
      if(k)out.take(k);
      ++q;
     }
     continue;
    }
    b.cut=value(strong,b,false);
    r.block<false,false>(b,strategy);
   }
  }
 }
 out.take(pack(dot(x+n-1,2),N-2));out.take(pack(dot(x+n-1,3),N-1));r.dots+=2;
 out.finish();
 stats[0]=r.dots+pilots;stats[1]=pilots;stats[2]=seeds.out.size();stats[3]=tiles;stats[4]=r.skipped;stats[5]=r.offered+4;
 if(out.out.size()>size_t(cap))return -int(out.out.size())-1;
 stats[6]=early;stats[7]=live;
 size_t j=0;
 for(auto k:out.out){
  result[j++]=k.end;result[j++]=grade(k.val);result[j++]=stamp(k.val);
 }
 return int(out.out.size());
}
