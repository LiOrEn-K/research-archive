// Find possible final or non-final dynamic/stored DEFLATE blocks; coordinates are physical bits.
#include <cstdio>
#include <fstream>
#include <vector>
#include <algorithm>
#include <cstring>
#include <cstdint>
#include <zlib.h>
#include <omp.h>
using namespace std;
using u64=uint64_t;using B=unsigned char;
struct Hit{u64 a,b;int n,type;};
static int kraft[1<<18];static B dict0[32768];
inline void test(B*p,int off,int n,u64 pos,vector<Hit>&h){
 z_stream z{}; unsigned char out[65536];
 if(inflateInit2(&z,-15))return;
 inflateSetDictionary(&z,dict0,sizeof(dict0));
 int first=off!=0;if(first)inflatePrime(&z,8-off,(*p)>>off);
 z.next_in=p+first;z.avail_in=min(n-first,131072);
 int rc;
 do{z.next_out=out;z.avail_out=sizeof(out);rc=inflate(&z,Z_BLOCK);}
 while(rc==Z_OK && !(z.data_type&128) && z.total_out<4194304 && z.avail_in);
 if((z.data_type&128)&&z.total_in>256){
  u64 end=pos-off+8*(first+z.total_in)-(z.data_type&63);
  h.push_back({pos,end,(int)z.total_out,(z.data_type&64)?3:2});
 }
 inflateEnd(&z);
}
int main(int argc,char**argv){
 if(argc<2)return 2;
 for(int i=1;i<int(1<<18);i++)kraft[i]=kraft[i>>3]+((i&7)?(128>>(i&7)):0);

 ifstream f(argv[1],ios::binary);if(!f)return 2;
 const int chunk=8388608;
 vector<B>buf(chunk+131072+64);
 f.seekg(0,ios::end);long long len=f.tellg();if(len>8589934592LL)return 3;
 for(long long base=0;base<len;base+=chunk){
  f.seekg(base);int n=(int)min(len-base,(long long)buf.size()-16);if(!f.read((char*)buf.data(),n))return 4;
  int lim=min(n-10,chunk);
  vector<Hit>bank[8];
  #pragma omp parallel for num_threads(3) schedule(static)
  for(int i=0;i<lim;i++){
   B*p=buf.data()+i;u64 v;memcpy(&v,p,8);
   if((p[0]^p[2])==255 && (p[1]^p[3])==255 && base+i>0 ){
    int L=p[0]+256*p[1];if(L>256&&i+4+L<=n)bank[omp_get_thread_num()].push_back({8ull*(base+i-1),8ull*(base+i+4+L),L,0});
   }
   if(!v || v==~u64(0))continue;
   // The three low bits must be 10x; h ranges from 12 to 19.
   unsigned mask=(v>>2)&~(v>>1)&(v>>16)&255;
   while(mask){
    int k=__builtin_ctz(mask);mask&=mask-1;
    u64 w=v>>k;if((w&248)>232||(w&7936)>7424)continue;
    int h=4+((w>>13)&15);
    u64 b=w>>17;
    int rem=128-kraft[b&262143]-kraft[(b>>18)&262143];
    if(rem<0)continue;
    if(h>12){
     u64 t;memcpy(&t,p+6,8);t>>=(5+k);
     int r=h-12;
     rem-=kraft[t&((1<<min(18,r*3))-1)];
     if(r==7)rem-=kraft[(t>>18)&7];
    }
    if(rem==0)test(p,k,n-i,8ull*(base+i)+k,bank[omp_get_thread_num()]);
   }
  }
  for(auto& hs:bank)for(auto a:hs)printf("%llu %llu %d %d\n",(unsigned long long)a.a,(unsigned long long)a.b,a.n,a.type);
 }return 0;
}