// Stateless syntax / byte-count bridge. No zero-dictionary bytes go into a recovered archive.
#include <zlib.h>
#include <cstdint>
#include <vector>
#include <cstring>
#include <algorithm>
using namespace std;
using B=unsigned char;
#if defined(_WIN32)
#define API extern "C" __declspec(dllexport)
#else
#define API extern "C"
#endif
static const B zeros[32768]={};
API int edge(const B*l,int nl,int phase,const B*r,int nr,int head,int stored,int G,int*result){
 if(!l||!r||!result||G!=4096||nl<=0||nr<=0||nl>8*G||nr>8*G+16||phase<0||phase>7||head<=0||head>nr*8)return -1;
 int count=0;
 z_stream z{};
 if(inflateInit2(&z,-15)!=Z_OK)return -1;
 inflateSetDictionary(&z,zeros,32768);
 if(phase)inflatePrime(&z,8-phase,l[0]>>phase);
 B buf[65536];int prev=phase?1:0;
 for(int i=(nl-1)%G+1;i<=nl;i+=G){
  z.next_in=const_cast<B*>(l)+prev;z.avail_in=i-prev;
  int rc;
  do{
   z.next_out=buf;z.avail_out=sizeof buf;rc=inflate(&z,Z_BLOCK);
  }while(rc==Z_OK&&!(z.data_type&128)&&z.avail_in&&z.total_out<4194304);
  if(rc!=Z_OK||(z.data_type&128)||z.avail_in||z.total_out>=4194304)break;
  prev=i;
  for(int j=0;8*j<head && j<8*G;j+=G){
   z_stream t{};if(inflateCopy(&t,&z)!=Z_OK){inflateEnd(&z);return -1;}
   t.next_in=const_cast<B*>(r)+j;t.avail_in=nr-j;
   do{
    t.next_out=buf;t.avail_out=sizeof buf;rc=inflate(&t,Z_BLOCK);
   }while(rc==Z_OK&&!(t.data_type&128)&&t.avail_in&&t.total_out<4194304);
   if(rc==Z_OK&&(t.data_type&128)&&t.total_out<4194304){
    int b=(nr-t.avail_in)*8-(t.data_type&63);
    // Unknown alignment of a stored block: the 3 header bits must be zero.
    bool ok=b==head;
    if(stored){
     ok=(b>=j*8 && b>=head-2 && b<=head+5 && b+3<=nr*8);
     if(ok)for(int q=0;q<3;q++)if((r[(b+q)/8]>>((b+q)%8))&1)ok=false;
    }
    if(ok&&count<64){
     int*tgt=result+4*count++;tgt[0]=i;tgt[1]=j;tgt[2]=int(t.total_out);tgt[3]=b;
    }
   }
   inflateEnd(&t);
  }
 }
 inflateEnd(&z);return count;
}
// Preserve physical byte alignment across stored blocks. If final=0 the
// exact stop bit must be an end-of-block. If final=1 require exact EOF.
API int part(const B*bytes,int size,int phase,int stop,int last,const B*dict,int nd,B*out,int cap){
 if(!bytes||!out||!dict||size<=0||size>24000000||cap<=0||cap>64000001||phase<0||phase>7||stop<1||stop>size*8||nd<0||nd>32768)return -1;
 z_stream t{};
 if(inflateInit2(&t,-15)!=Z_OK)return -1;
 if(nd)inflateSetDictionary(&t,dict,nd);
 if(phase)inflatePrime(&t,8-phase,bytes[0]>>phase);
 t.next_in=const_cast<B*>(bytes)+(phase!=0);t.avail_in=size-(phase!=0);
 t.next_out=out;t.avail_out=cap;
 int ans=-1;
 for(int i=0;i<100000;i++){
  int rc=inflate(&t,Z_BLOCK);
  int bits=(size-t.avail_in)*8-(t.data_type&63);
  if(rc==Z_STREAM_END){
   if(last&&t.avail_in==0&&t.avail_out>0)ans=t.total_out;
   break;
  }
  if(rc!=Z_OK||!t.avail_out)break;
  if(!last && (t.data_type&128) && bits==stop && !(t.data_type&64)){ans=t.total_out;break;}
  if(bits>stop)break;
 }
 inflateEnd(&t);return ans;
}
API unsigned int append_crc(unsigned int a,unsigned int b,int n){
 return (unsigned int)crc32_combine(a,b,n);
}
static inline int tag(const B*base,const B*low,const B*hi,int i){
 if(hi)return (low[i]^base[i])|((hi[i]^base[i])<<8);
 #ifdef SKIP
 int p=base[i],q=low[i];
 return p==q?0:1+p+256*(q-int(q>p));
 #else
 int k=base[i]^low[i];
 return k==0?0:1+base[i]+256*(k-1);
 #endif
}
API int mark(const B*base,const B*low,const B*hi,int n,B*live){
 if(!base||!low||!live||n<0)return -1;
 memset(live,0,32768);
 for(int i=0;i<n;i++){
  int t=tag(base,low,hi,i);
  if(t>32768)return -1;
  if(t)live[t-1]=1;
 }
 return 0;
}
API int project(const B*hist,const B*live,B*buf){
 int n=0;
 for(int i=0;i<32768;i++)if(live[i])buf[n++]=hist[i];
 return n;
}
// Patch only the marker-dependent bytes of a fixed topology after a mask probe.
API int build_index(const B*base,const B*low,const B*hi,int n,int*pairs,int capacity){
 int k=0;
 for(int i=0;i<n;i++){
  int t=tag(base,low,hi,i);
  if(!t)continue;
  if(t>32768 || k>=capacity)return -1;
  pairs[k*2]=i;pairs[k*2+1]=t-1;k++;
 }
 return k;
}
API unsigned int fill_crc(B*base,int n,const B*dict,int*pairs,int count){
 for(int q=0;q<count;q++)base[pairs[2*q]]=dict[pairs[2*q+1]];
 return (unsigned int)crc32(0,base,n);
}