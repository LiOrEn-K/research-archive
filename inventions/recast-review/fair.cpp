// Build in this directory: g++ -O3 -std=c++17 -static -shared -DNDEBUG fair.cpp -o fair.dll -lz
// Original code below is compiled from the pinned source, not reimplemented.
#include "../../再铸/程序/slope.cpp"
extern "C" __declspec(dllexport) int strong(int n,int d,const B*old,int t,const int*S,const B*H,int h,U seed,U crc,int*hits,int mode){
 if(mode==1||mode==2)return sweep_cut(n,d,old,t,S,H,h,seed,crc,hits,mode);
 if(n<=0||n>16384||d<1||d>1536||t<1||t>4194304||h<0||h>32768||!old||!S||!H||!hits||(mode!=0&&mode!=3))return -1;
 try{
  int found=0;
  vector<B> tail(t);
  for(int j=0;j<t;j++){
   int u=S[j];if(u< -n-h||u>255)return -1;
   tail[j]=u>=0?u:(u< -n?H[h+n+u]:old[d+n+u]);
  }
  if(mode==0){
   // Adjacency lists. Do not rewrite a descendant unless its root changes.
   vector<int> head(n,-1),link(t);
   for(int j=0;j<t;j++)if(S[j]<0&&S[j]>=-n){
    int i=n+S[j];link[j]=head[i];head[i]=j;
   }
   vector<B> all(n+t);
   memcpy(all.data(),old+d,n);memcpy(all.data()+n,tail.data(),t);
   if(crc32(seed,all.data(),n+t)==crc) hits[found++]=0;
   for(int i=0;i<n;i++){
    if(old[i]==old[d+i])continue;
    all[i]=old[i];
    for(int j=head[i];j>=0;j=link[j])all[n+j]=old[i];
    if(crc32(seed,all.data(),n+t)==crc)hits[found++]=i+1;
   }
   return found;
  }
  // Direct event at each affected byte. No 8-column table. Same 4 bytes per root.
  U base=crc32(crc32(seed,old+d,n),tail.data(),t);
  if(base==crc)hits[found++]=0;
  vector<U>w(n);U u=1;
  for(int j=t-1;j>=-n;j--){
   int v=j<0?j:S[j];
   if(v<0&&v>=-n){int i=n+v;B diff=old[i]^old[d+i];if(diff)w[i]^=mul(u,diff);}
   u=(u>>8)^table.shift[u&255];
  }
  for(int i=0;i<n;i++){
   if(old[i]==old[d+i])continue;
   base^=w[i];if(base==crc)hits[found++]=i+1;
  }
  return found;
 }catch(...){return -1;}
}