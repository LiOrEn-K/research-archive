// Independent DEFLATE suffix parser, records relative-address use in actual copies.
#include "codebook.hpp"
extern "C" __declspec(dllexport) int suffix(const B*tail,int nt,int skip,int last,const B*lit,const B*dis,int budget,int* output,int cap){
 if(!tail||!lit||!dis||nt<1||nt>(1<<22)||skip<0||skip>47||last<0||last>1||budget<1||budget>33554432||!output||cap<1||cap>4194304)return -1;
 try{
  Bits bits;bits.v.assign(tail,tail+nt);bits.v.resize(nt+16);bits.limit=nt*8;
  Block h{};h.type=2;h.L.assign(lit,lit+288);h.D.assign(dis,dis+32);
  h.hx.build(h.L);h.hy.build(h.D);
  int pos=skip;bool fin=last;
  int n=0;
  while(true){
   if(h.type==0){
    pos=(pos+7)&~7;int len=bits.get(pos,16);
    if((len^bits.get(pos,16))!=65535||len>budget-n||pos+len*8>bits.limit)return -1;
    for(int j=0;j<len;j++)if(n+j<cap)output[n+j]=bits.v[(pos/8)+j];
    n+=len;pos+=8*len;
   }else{
    while(true){
     if(pos>=bits.limit)return -1;
     Cmd t=h.read(bits,pos);
     if(pos>bits.limit||t.sym<0)return -1;
     if(t.sym==256)break;
     if(t.len>budget-n)return -1;
     if(n<cap){
      if(t.dist){
       for(int j=n;j<min(n+t.len,cap);j++){int u=j-t.dist;output[j]=u<0?u:output[u];}
      }else output[n]=t.sym;
     }
     n+=t.len;
    }
   }
   if(fin)break;
   fin=bits.get(pos,1);h.type=bits.get(pos,2);
   if(h.type==3)return -1;
   if(h.type)h.table(bits,pos);
  }
  if((pos+7)/8!=nt)return -1;
  return n;
 }catch(...){return -1;}
}
// Signed suffix labels are roots, not immediate distances. reflected polynomial.
static inline U tick(U a){return (a>>1)^((0u-(a&1))&0xedb88320u);}
struct Matrix{
 U bit[8]{};
 U operator()(B v)const{
  U r=0;while(v){int k=__builtin_ctz((unsigned)v);r^=bit[k];v&=v-1;}return r;
 }
};
extern "C" __declspec(dllexport) int fold(int n,int m,const int* tail,Matrix* map){
 if(!tail||!map||n<1||n>16384||m<0||m>4194304)return -1;
 U a=1;int refs=0;
 for(int i=m-1;i>=-n;i--){
  int p=i<0?i:tail[i];
  if(i>=0&&p<0&&p>=-n)refs++;
  Matrix* h=p<0&&p>=-n?map+(p+n):nullptr;
  if(h)for(int j=7;j>=0;j--)h->bit[j]^=(a=tick(a));
  else for(int j=7;j>=0;j--)a=tick(a);
 }
 return refs;
}
// A gap reconstructed with (i) a left and right track separated by 0,1 or 2
// unconstrained bytes or (ii) a middle track corresponding to a second cut.
static int invert(const Matrix* a,int k,U syndrome,int* ans){
 U col[32]={},which[32]={},nullv[16]={};int d=0;
 for(int j=0;j<8*k;j++){
  U s=a[j/8].bit[j%8],x=1u<<j;
  while(s){
   int t=__builtin_ctz(s);
   if(!col[t]){col[t]=s;which[t]=x;break;}
   s^=col[t];x^=which[t];
  }
  if(!s)nullv[d++]=x;
 }
 U x=0;
 while(syndrome){
  int t=__builtin_ctz(syndrome);
  if(!col[t])return 0;
  syndrome^=col[t];x^=which[t];
 }
 int count=1<<min(d,3);
 for(int i=0;i<count;i++){
  U v=x;for(int j=0;j<d;j++)if(i>>j&1)v^=nullv[j];ans[i]=v;
 }
 return count;
}
extern "C" __declspec(dllexport) int splice_search(int n,const Matrix* map,U goal,const B* d,int m,int* out,int lim,int two){
 if(!map||!d||!out||lim<1||lim>4096||n<1||n>16384||m<1||m>32768)return -1;
 try{
  int delta=m-n,count=0;
  vector<U>a(n+1),c(n+1);
  for(int j=0;j<n;j++)a[j+1]=a[j]^(j<m?map[j](d[j]):0);
  for(int j=n-1;j>=0;j--)c[j]=c[j+1]^(j+delta>=0?map[j](d[j+delta]):0);
  auto put=[&](int k,int i,int j,int x){
   if(count>=lim)return;
   int *p=out+4*count++;p[0]=k;p[1]=i;p[2]=j;p[3]=x;
  };
  // Empty middle. All redundant representations of one deletion collapse.
  if(delta>=0)for(int i=0;i<=n;i++)
   if((a[i]^c[i])==goal&&(i==0||d[i-1]!=d[i-1+delta]))put(0,i,i,0);
  for(int k=max(1,-delta);k<=two&&k<=2;k++){
   for(int i=0;i+k<=n;i++){
    int ans[8];int cnt=invert(map+i,k,goal^a[i]^c[i+k],ans);
    for(int t=0;t<cnt;t++)put(k,i,i+k,ans[t]);
   }
  }
  // Two strictly separated deletions. Index left ends as right end advances.
  if(delta>=2&&delta<=1536){
   int size=1;while(size<2*n)size*=2;
   vector<int> head(size,-1),next(n);vector<U>key(n);
   for(int u=1;u<delta;u++){
    if(u>6&&delta-u>6&&u*2!=delta)continue;
    fill(head.begin(),head.end(),-1);U mid=0;
    for(int i=0;i<n;i++){
     if(i==0||d[i-1]!=d[i-1+u]){
      key[i]=a[i]^mid;int bucket=key[i]&(size-1);next[i]=head[bucket];head[bucket]=i;
     }
     mid^=map[i](d[i+u]);int j=i+1;
     if(d[j-1+u]==d[j-1+delta])continue;
     U y=goal^c[j]^mid;
     for(int t=head[y&(size-1)];t>=0;t=next[t])if(key[t]==y)put(-1,t,j,u);
    }
   }
  }
  return count;
 }catch(...){return -1;}
}