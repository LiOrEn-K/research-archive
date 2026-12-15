// Two history lanes carrying change events; one endpoint per event, 255 slots per row.
#include <algorithm>
#include <vector>
#include <cstdint>
#include <cstring>
#include <zlib.h>
using namespace std;
using U=uint32_t;using B=uint8_t;
extern "C" __declspec(dllexport) int orient(int n,const B* b,const B* c,B* a,B* d,int *st){
 if(n<1||n>32768||!b||!c||!a||!d||!st)return -1;
 try{
  vector<int> row[256],rest;
  for(int i=0;i<n;i++){
   a[i]=d[i]=b[i];if(b[i]==c[i])continue;
   if(row[b[i]].size()<255)row[b[i]].push_back(i);else rest.push_back(i);
  }
  int cheap=0,reroute=0,deep=0,flips=0;
  for(int i:rest){
   int x=b[i],y=c[i];
   if(row[y].size()<255){row[y].push_back(i);cheap++;continue;}
   int from[256],via[256],todo[256],k=0,j=0,end=-1;
   fill(from,from+256,-1);
   from[x]=from[y]=-2;todo[k++]=x;todo[k++]=y;
   while(j<k&&end<0){
    int u=todo[j++];
    for(int h=0;h<(int)row[u].size();h++){
     int e=row[u][h],v=b[e]^c[e]^u;
     if(from[v]!=-1)continue;
     from[v]=u;via[v]=h;
     if(row[v].size()<255){end=v;break;}
     todo[k++]=v;
    }
   }
   if(end<0)return 0; // no endpoint orientation; caller falls back
   int depth=0;
   while(from[end]>=0){
    int u=from[end],t=via[end];row[end].push_back(row[u][t]);
    row[u][t]=row[u].back();row[u].pop_back();end=u;depth++;
   }
   row[end].push_back(i);reroute++;deep=max(deep,depth);
  }
  for(int x=0;x<256;x++){int r=0;for(int i:row[x]){
    a[i]=x;d[i]=(x+(++r))&255;flips+=x!=b[i];
  }}
  st[0]=rest.size();st[1]=cheap;st[2]=reroute;st[3]=deep;st[4]=flips;
  return 1;
 }catch(...){return -1;}
}
static inline U tick(U a){return (a>>1)^(0xedb88320u&(0u-(a&1)));}
extern "C" __declspec(dllexport) int reverse_events(int n,const B*b,const B*c,const B*a,const B*d,int m,const B*p,const B*q,U *v,U*rev){
 if(!b||!c||!a||!d||!p||!q||!v||!rev||n<1||n>32768||m<n||m>33554432)return -1;
 try{
  vector<uint16_t> code(65536);
  for(int i=0;i<n;i++){
   if(b[i]==c[i]){if(a[i]!=b[i]||d[i]!=b[i])return -1;continue;}
   int key=a[i]*256+d[i];
   if(a[i]==d[i]||(a[i]!=b[i]&&a[i]!=c[i])||code[key])return -1;
   code[key]=i+1;
  }
  U r=1,fix=0;int changed=0;
  for(int j=m-1;j>=0;j--){
   if(p[j]==q[j]){for(int h=0;h<8;h++)r=tick(r);continue;}
   int i=code[p[j]*256+q[j]]-1;if(i<0)return -1;
   int delta=b[i]^c[i];U w=0;
   for(int h=7;h>=0;h--){r=tick(r);w^=r&(0u-((delta>>h)&1));}
   v[i]^=w;changed+=a[i]!=b[i];
  }
  for(int i=0;i<n;i++)if(a[i]!=b[i])fix^=v[i];
  *rev=fix;return changed;
 }catch(...){return -1;}
}
// Retain bit alignment when later blocks are stored: put the first r bits into
// stock zlib's bit accumulator instead of moving a byte-alignment boundary.
extern "C" __declspec(dllexport) int lane(const B*src,int n,int r,int w,const B*hist,int h,B*dst,int m,int complete){
 if(!src||!hist||!dst||n<1||n>8388608||r<0||r>7||w<0||w>255||h<0||h>32768||m<1||m>33554432)return -1;
 z_stream z{};
 if(inflateInit2(&z,-15)!=Z_OK)return -1;
 int ok=1;
 if(r&&inflatePrime(&z,r,w)!=Z_OK)ok=0;
 if(h&&inflateSetDictionary(&z,hist,h)!=Z_OK)ok=0;
 z.next_in=const_cast<B*>(src);z.avail_in=n;
 z.next_out=dst;z.avail_out=m+(complete?1:0);
 int rc=ok?inflate(&z,Z_NO_FLUSH):Z_DATA_ERROR;
 ok=z.total_out==(unsigned)m&&(complete?(rc==Z_STREAM_END&&z.avail_in==0):(rc==Z_OK||rc==Z_STREAM_END));
 inflateEnd(&z);return ok;
}
extern "C" __declspec(dllexport) const char* engine(){return zlibVersion();}
