// Phase 17. No directory, allocation tables or true positions are used.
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
// No footer read at this meeting point. Keep a private intermediate trace only.
#include <cstring>
#include <cstdio>
#include <vector>
#include <array>
using U=uint32_t;
struct Event { U cut,off,n,crc;B data[32768];};
static_assert(sizeof(Event)==32784);
API int record(const B*prefix,int n,const B*tail,int size,int last,I head,I begin,I end,I*counters,const wchar_t*path){
 if(!prefix||!tail||!counters||n<1||size<1||n>67108864||size>65536||last<=0||last>size*8||!path)return -1;
 std::fill(counters,counters+9,0);
 struct Writer{FILE*f;~Writer(){if(f)fclose(f);}} file{_wfopen(path,L"wb")};
 if(!file.f)return -1;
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
     if(w.total_out<32768){counters[2]++;break;}
     Event e;e.cut=cut;e.off=j;e.n=w.total_out;e.crc=w.adler;
     uInt stored=0;
     if(inflateGetDictionary(&w,e.data,&stored)!=Z_OK||stored!=32768)return -3;
     if(fwrite(&e,sizeof e,1,file.f)!=1)return -2;
     k++;break;
    }
    if(at>=last)break;
   }
   counters[5]+=size-j-w.avail_in;
   counters[6]+=w.total_out-z.total_out;
  }
 }
 return k;
}
API int stock17(const B*input,int size,int phase,const B*events,int rows,int output,U*result){
 if(!input||size<=0||phase<0||phase>7||rows<=0||output<1||!events||!result)return -1;
 B buf[65536];const Event* all=reinterpret_cast<const Event*>(events);
 for(int j=0;j<rows;++j){
  const auto&e=all[j];
  Guard g;auto&z=g.s;
  if(inflateInit2(&z,-15)!=Z_OK)return -1;
  g.active=true;
  if(inflateSetDictionary(&z,e.data,32768)!=Z_OK)return -1;
  if(phase&&inflatePrime(&z,8-phase,input[0]>>phase)!=Z_OK)return -1;
  z.next_in=(B*)input+!!phase;z.avail_in=size-!!phase;
  U v=e.crc;
  while(true){
   z.next_out=buf;z.avail_out=sizeof buf;
   int r=inflate(&z,Z_NO_FLUSH);
   if(z.total_out>(unsigned)output)return -2;
   v=crc32(v,buf,sizeof(buf)-z.avail_out);
   if(r==Z_STREAM_END)break;
   if(r!=Z_OK)return -3;
  }
  if(z.avail_in||z.total_out!=(unsigned)output)return -4;
  result[j]=v;
 }
 return 0;
}