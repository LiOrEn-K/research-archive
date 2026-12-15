// Separate reference. All edges use unmodified zlib's ordinary gzip mode.
// No Huffman token parser, file names, checksums or true offsets as inputs.
// Input band on stdin. Emit paths as alternating physical lengths and gaps.
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <array>
#include <vector>
#include <stdexcept>
#include <zlib.h>
#ifdef _WIN32
#include <io.h>
#include <fcntl.h>
#endif
using std::min;
using B=unsigned char;
using I=uint64_t;
static constexpr int G=4096;
static constexpr I LIMIT=1ull<<28;
static B buffer[65536];
struct Step{
 z_stream z{};
 bool active=false;
 Step(){active=inflateInit2(&z,31)==Z_OK;if(!active) throw std::runtime_error("init");}
 Step(const Step&)=delete;
 explicit Step(Step*parent){active=inflateCopy(&z,&parent->z)==Z_OK;if(!active) throw std::runtime_error("clone");}
 ~Step(){if(active)inflateEnd(&z);}
 // return -1: dead; 0: eligible prefix; 1: complete member.
 int push(B*data,int size){
  z.next_in=data;z.avail_in=size;
  while(true){
   z.next_out=buffer;z.avail_out=sizeof buffer;
   int code=inflate(&z,Z_NO_FLUSH);
   if(z.total_out>LIMIT)return -1;
   if(code==Z_STREAM_END)return 1;
   if(code==Z_BUF_ERROR&&!z.avail_in)return 0;
   if(code==Z_DATA_ERROR||code==Z_NEED_DICT)return -1;
   if(code!=Z_OK)throw std::runtime_error("inflate failed");
   if(!z.avail_in&&z.avail_out)return 0;
  }
 }
};
int main(int argc,char**argv){
#ifdef _WIN32
 _setmode(_fileno(stdin),_O_BINARY);
#endif
 if(argc!=6)return 2;
 int P=std::atoi(argv[1]),K=std::atoi(argv[2]),S=std::atoi(argv[3]);
 int mod=std::atoi(argv[4]),part=std::atoi(argv[5]);
 if(P<3||P>16||K<1||K>64||S<1||S>G*64||mod<1||part<0||part>mod)return 2;
 std::vector<B>d((P+3*K)*G+S);
 int n=int(fread(d.data(),1,d.size(),stdin));if(!n||ferror(stdin))return 3;
 Step start;
 bool sep=false;
 I v[12]={};
 printf("{\"version\":\"%s\",\"paths\":[",zlibVersion());
 for(int a=G;a<=(P-2)*G&&a<n;a+=G){
  if(start.push(d.data()+a-G,G)!=0)break;
  v[0]++;
  for(int p=G;p<=K*G;p+=G){
   int r=a+p;
   if(r+4*G>=n)break;
   v[1]++;
   Step sec(&start);
   for(int b=G;a+b<=(P-1)*G&&r+b+3*G<n;b+=G){
    if(sec.push(d.data()+r+b-G,G)!=0)break;
    if(b==G)v[2]++;
    v[3]++;
    for(int q=G;q<=K*G;q+=G){
     int s=r+b+q;
     if(s+2*G>=n)break;
     v[4]++;
     Step third(&sec);
     for(int c=G;a+b+c<=P*G&&s+c+G<n;c+=G){
      if(third.push(d.data()+s+c-G,G)!=0)break;
      v[5]++;
      int bound=min(K,(n-1-s-c)/G);
      v[6]+=bound;
      // part=mod counts all viable prefix paths but skips suffix trials.
      if(((p/G-1)%mod)!=part)continue;
      v[7]++;
      for(int t=G;t<=bound*G;t+=G){
       int y=s+c+t;int z=min(S,n-y);
       Step end(&third);
       int code=end.push(d.data()+y,z);
       int consumed=z-int(end.z.avail_in);
       v[8]++;v[9]+=consumed;v[10]+=end.z.total_out-third.z.total_out;
       if(code==1&&consumed>0){
        v[11]++;
        printf("%s[%d,%d,%d,%d,%d,%d,%d]",sep?",":"",a,p,b,q,c,t,consumed);
        sep=true;
       }
      }
     }
    }
   }
  }
 }
 printf("],\"stats\":[");
 for(int j=0;j<12;j++)printf("%s%llu",j?",":"",(unsigned long long)v[j]);
 printf("]}\n");return 0;
}