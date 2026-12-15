// Independent reference; neither token parsers nor file allocation records.
// For this regression only, 64 KiB first/middle, two forward gaps <=512 KiB,
// at most 256 KiB after second gap, first gzip member, 256 MiB output cap.
#include <zlib.h>
#include <cstdint>
#include <algorithm>
using B=unsigned char;using I=int64_t;
static constexpr int G=4096,MAXOUT=268435456;
struct Z{
 z_stream v{};bool open=false;
 ~Z(){if(open)inflateEnd(&v);}
 bool start(){return open=inflateInit2(&v,31)==Z_OK;}
 bool copy(Z&x){return open=inflateCopy(&v,&x.v)==Z_OK;}
 // zero: needs input, one: exact end reached; negative: failed
 int run(const B*d,int n){
  v.next_in=(B*)d;v.avail_in=n;
  B tmp[65536];
  for(;;){
   v.next_out=tmp;v.avail_out=sizeof tmp;
   int rc=inflate(&v,Z_NO_FLUSH);
   if(v.total_out>MAXOUT)return -1;
   if(rc==Z_STREAM_END)return 1;
   if(rc==Z_BUF_ERROR&&!v.avail_in)return 0;
   if(rc!=Z_OK)return -1;
   if(!v.avail_in&&v.avail_out)return 0;
  }
 }
};
extern "C" __declspec(dllexport)
int plain(const B*d,int n,int first,int skip,I*metrics,int*triples){
 if(!d||!metrics||!triples||n<1||n>1441792||first<1||first>16||skip<1||skip>128)return -1;
 std::fill(metrics,metrics+5,0);
 int c=first*G,p=c+skip*G,k=0;
 if(p+2*G>=n)return 0;
 Z mid;
 if(!mid.start())return -2;
 if(mid.run(d,c)!=0)return 0;
 metrics[0]++;
 for(int m=1;m<=16&&p+(m+1)*G<n;m++){
  if(mid.run(d+p+(m-1)*G,G)!=0)break;
  metrics[1]++;
  for(int g=1;g<=128;g++){
   int y=p+(m+g)*G;if(y>=n)break;
   Z end;if(!end.copy(mid))return -3;
   int span=std::min(262144,n-y);
   int ok=end.run(d+y,span);
   metrics[2]++;
   int consumed=span-end.v.avail_in;
   metrics[3]+=consumed;metrics[4]+=end.v.total_out-mid.v.total_out;
   if(ok==1&&consumed>0){
    triples[k*3]=m*G;triples[k*3+1]=g*G;triples[k*3+2]=consumed;k++;
   }
  }
 }
 return k;
}