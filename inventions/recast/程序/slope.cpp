// Reuse a resolved suffix. Control 0 re-expands with all cuts. Control 1 tabulates
// all eight coefficients per root. Mode 2 evaluates only the switched-byte response.
#include "scalar.cpp"
extern "C" __declspec(dllexport) int sweep_cut(int n,int d,const B*old,int t,const int*S,const B*H,int h,U seed,U crc,int*hits,int mode){
 if(n<=0||n>16384||d<1||d>1536||t<1||t>4194304||h<0||h>32768||!old||!S||!H||!hits||mode<0||mode>2)return -1;
 try{
  vector<B> tail(t);
  for(int j=0;j<t;j++){
   int u=S[j];
   if(u< -n-h||u>255)return -1;
   tail[j]=u>=0?u:(u< -n?H[h+n+u]:old[d+n+u]);
  }
  int found=0;
  if(mode==0){
   // Copy only positions affected by any candidate. Keep known tail bytes.
   vector<pair<int,int>> refs;
   for(int j=0;j<t;j++)if(S[j]<0&&S[j]>=-n&&old[n+S[j]]!=old[n+S[j]+d])refs.emplace_back(j,n+S[j]);
   for(int i=0;i<=n;i++){
    if(i&&old[i-1]==old[i-1+d])continue;
    for(auto z:refs)tail[z.first]=old[z.second+(z.second<i?0:d)];
    U x=crc32(crc32(seed,old,i),old+i+d,n-i);
    if(crc32(x,tail.data(),t)==crc)hits[found++]=i;
   }
   return found;
  }
  U base=crc32(crc32(seed,old+d,n),tail.data(),t);
  if(base==crc)hits[found++]=0;
  vector<U> w(n*(mode==1?8:1));
  U u=1;
  for(int j=t-1;j>=-n;j--){
   int v=j<0?j:S[j];
   if(mode==1&&v<0&&v>=-n){
    for(int k=7;k>=0;k--)w[8*(v+n)+k]^=(u=tick(u));
   }else{
    if(v<0&&v>=-n)w[v+n]^=u;
    u=(u>>8)^table.shift[u&255];
   }
  }
  for(int i=0;i<n;i++){
   B diff=old[i]^old[i+d];
   if(!diff)continue;
   if(mode==1){
    for(int j=0;j<8;j++)if((diff>>j)&1)base^=w[i*8+j];
   }else base^=mul(w[i],diff);
   if(base==crc)hits[found++]=i+1;
  }
  return found;
 }catch(...){return -1;}
}