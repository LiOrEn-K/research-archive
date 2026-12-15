// Phase 8. No directory, allocation tables or true positions are used.
// Work on bounded slices; bit positions relative to the slice fit in int.
#include <zlib.h>
#include <algorithm>
#include <cstdint>
using B=unsigned char;using I=int64_t;
#define API extern "C" __declspec(dllexport)
static const B zeros[32768]={};
struct Guard {
 z_stream s{};bool active=false;
 ~Guard(){if(active)inflateEnd(&s);}
};
API int track(const B*d,int n,int phase,I*res,int*starts,int cap){
 if(!d||n<=0||n>67108864||phase<0||phase>7||!res||!starts||cap<2)return -1;
 Guard g;auto&z=g.s;
 if(inflateInit2(&z,-15)!=Z_OK)return -1;
 g.active=true;
 if(inflateSetDictionary(&z,zeros,sizeof zeros)!=Z_OK)return -1;
 if(phase&&inflatePrime(&z,8-phase,d[0]>>phase)!=Z_OK)return -1;
 z.next_in=(B*)d+!!phase;z.avail_in=n-!!phase;
 B buf[65536];int k=0;
 res[0]=res[1]=res[2]=0;
 while(z.total_out<=268435456){
  z.next_out=buf;z.avail_out=sizeof buf;
  int rc=inflate(&z,Z_BLOCK);
  res[2]=n-z.avail_in;
  if(rc!=Z_OK)break;
  if(!(z.data_type&128))continue;
  int bits=(n-z.avail_in)*8-(z.data_type&63);
  if(z.data_type&64){res[0]=(bits+7)/8;res[1]=z.total_out;break;}
  if(k>=cap)break;
  starts[k++]=bits;
 }
 return k;
}
// For every possible aligned prefix cut and possible tail entry within 64KiB
// before a surviving anchor, replay as far as its bit boundary. Reject on
// unmatched ISIZE residual, never report a successful file without CRC.
API int bridge(const B*prefix,int n,const B*tail,int size,int last,I head,I begin,I end,I quota,
 int use_quota,I*counters,int*pairs,int room){
 if(!prefix||!tail||!counters||!pairs||n<1||size<1||n>67108864||size>65536||last<=0||last>size*8||room<1)return -1;
 std::fill(counters,counters+9,0);
 Guard a;auto&z=a.s;
 if(inflateInit2(&z,31)!=Z_OK)return -1;
 a.active=true;
 B buf[65536];int k=0;
 for(int cut=4096;cut<=n;cut+=4096){
  z.next_in=(B*)prefix+cut-4096;z.avail_in=4096;
  do{
   z.next_out=buf;z.avail_out=sizeof buf;
   int r=inflate(&z,Z_NO_FLUSH);
   if(r!=Z_OK||z.total_out>268435456)return k;
  }while(z.avail_in);
  counters[0]++;
  for(int j=0;8*j<last;j+=4096){
   if((head<end&&head+cut>begin+j)||head+cut==begin+j)continue;
   counters[1]++;
   I diff=quota-z.total_out;
   bool eligible=diff>=0&&diff<=I(1032)*(size-j+8);
   if(eligible)counters[2]++;
   if(use_quota&&!eligible)continue;
   Guard g;auto&w=g.s;
   if(inflateCopy(&w,&z)!=Z_OK)return -1;
 g.active=true;
   w.next_in=(B*)tail+j;w.avail_in=size-j;
   while(true){
    w.next_out=buf;w.avail_out=sizeof buf;
    int rc=inflate(&w,Z_BLOCK);
    if(rc!=Z_OK||w.total_out>268435456)break;
    int at=(size-w.avail_in)*8-(w.data_type&63);
    if((w.data_type&128)&&at==last&&!(w.data_type&64)){
     counters[3]++;
     if(I(w.total_out)==quota){
      if(k==room)return -2;
      pairs[2*k]=cut;pairs[2*k+1]=j;k++;counters[4]++;
     }
     break;
    }
    if(at>=last)break;
   }
   counters[5]+=size-j-w.avail_in;
   counters[6]+=w.total_out-z.total_out;
   counters[7]++;
  }
 }
 return k;
}