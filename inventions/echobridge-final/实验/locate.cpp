// Use stock zlib to find block boundaries and the *real* history before a physical seam.
// File/reference step only; this is not an oracle-free carving front end.
#include <zlib.h>
#include <cstdint>
#include <cstring>
#include <algorithm>
using B=unsigned char;
using I=int64_t;
extern "C" __declspec(dllexport)
int locate(const B*raw,int n,const I*cuts,int m,I*index,int capacity,B*windows,I limit){
 if(!raw||n<2||!cuts||m<1||m>65536||!index||capacity<2||!windows||limit<=0)return -1;
 z_stream s{}; if(inflateInit2(&s,-15)!=Z_OK)return -1;
 s.next_in=(B*)raw;s.avail_in=n;
 int q=0,k=0;I sum=0,last=0;
 index[0]=index[1]=0;
 B old[32768]={},buf[65536];
 int ans=-2;
 while(true){
  s.avail_out=sizeof buf;s.next_out=buf;
  int r=inflate(&s,Z_BLOCK);sum+=sizeof(buf)-s.avail_out;
  if(sum>limit||r!=Z_OK)break;
  if(!(s.data_type&128))continue;
  I b=I(n-s.avail_in)*8-(s.data_type&63);
  if(b<=last||++k>=capacity)break;
  index[2*k]=b;index[2*k+1]=sum;
  while(q<m&&cuts[q]<b){
   memcpy(windows+size_t(q)*32768,old,32768);q++;
  }
  if(s.data_type&64){
   if(!s.avail_in&&q==m)ans=k;
   break;
  }
  last=b;
  if(q<m){
   unsigned used=0;
   if(inflateGetDictionary(&s,old,&used)!=Z_OK||used!=std::min<I>(sum,32768))break;
  }
 }
 inflateEnd(&s);
 return ans;
}