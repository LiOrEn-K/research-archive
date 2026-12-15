// Independent zlib heuristic. g++ -std=c++17 -O3 -static baseline.cpp -o baseline.exe -lz
// baseline raw N crcHex G stride phase [milliseconds=500]
// First valid answer, NOT proof of uniqueness. A timeout is inconclusive.
// All markers are normalized byte offsets: [0,a) [a+x,b+x) [b+G,M).
#include <algorithm>
#include <chrono>
#include <charconv>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <string_view>
#include <vector>
#include <zlib.h>
using namespace std;
using Timer=chrono::steady_clock;
using Bytes=vector<unsigned char>;
static void need(bool b,const char* m){if(!b)throw runtime_error(m);}
static unsigned num(string_view s,int base=10){
 if(base==16 && (s.substr(0,2)=="0x"||s.substr(0,2)=="0X"))s.remove_prefix(2);
 unsigned n=0;auto p=from_chars(s.data(),s.data()+s.size(),n,base);
 need(p.ec==errc{}&&p.ptr==s.data()+s.size(),"invalid argument");return n;
}
struct Stream {
 z_stream z{};
 Stream(){need(inflateInit2(&z,-15)==Z_OK,"inflateInit2");}
 explicit Stream(z_stream& source){need(inflateCopy(&z,&source)==Z_OK,"inflateCopy");}
 Stream(const Stream&)=delete;
 Stream& operator=(const Stream&)=delete;
 ~Stream(){inflateEnd(&z);}
 void start(Bytes& dest){z.next_out=dest.data();z.avail_out=unsigned(dest.size());}
 int feed(Bytes& src,int off,int len,int how=Z_NO_FLUSH){
  if(!len)return Z_OK;
  z.next_in=src.data()+off;z.avail_in=len;
  int rc=inflate(&z,how);
  need(rc==Z_OK||rc==Z_STREAM_END||rc==Z_BUF_ERROR||rc==Z_DATA_ERROR,"zlib failure");
  return rc;
 }
};
struct Guess{int x,last;};
struct Search {
 Bytes d,out;
 unsigned crc;
 int N,G,S,ph,L,budget;
 long long probes=0,tries=0,clones=0,prefixes=0,grid=0;
 int first_stop=-1,stop_rc=0,ah=-1,xh=-1,bh=-1;
 bool aborted=false;
 Timer::time_point start;
 double ms()const{return chrono::duration<double,milli>(Timer::now()-start).count();}
 bool expired(){return aborted=ms()>=budget;}
 int floor_grid(int p)const{return p<ph?ph-S:ph+(p-ph)/S*S;}
 // An invalid code reported AFTER consuming t bytes may already have
 // prefetched a few more bytes than required; t is an upper bound, not a cut.
 int consumed(Stream& s)const{return min(L,int(s.z.total_in));}
 bool fits(Stream& s)const{return !s.z.avail_in&&s.z.total_out<=unsigned(N);}
 bool good(Stream& s,int rc)const{
  return rc==Z_STREAM_END&&s.z.total_in==unsigned(L)&&s.z.total_out==unsigned(N)
         &&!s.z.avail_in&&crc32(0,out.data(),N)==crc;
 }
 bool prefix(Stream& p,int a){
  p.start(out);prefixes++;
  return p.feed(d,0,a)==Z_OK&&fits(p);
 }
 // Check b in reverse order. Advance the middle once to the lower bound,
 // then retain checkpoints within one small batch. The underlying output
 // is also used in reverse order, so no overwritten bytes are read.
 bool window(Stream& p,int a,Guess v,int high,int low){
  constexpr int batch=32;
  high=min(high,v.last);low=max(low,a+S);
  while(high>=low){
   if(expired())return false;
   int base=max(low,high-(batch-1)*S);
   Stream mid(p.z);clones++;
   int rc=mid.feed(d,a+v.x,base-a);
   vector<unique_ptr<Stream>> save;
   for(int b=base;b<=high;b+=S){
    if(!fits(mid))break;
    if(rc==Z_STREAM_END){
     if(b==L){
      tries++;
      if(good(mid,rc)){ah=a;xh=v.x;bh=b;return true;}
     }
     break;
    }
    if(rc!=Z_OK||b==L)break;
    save.push_back(make_unique<Stream>(mid.z));clones++;
    if(b<high)rc=mid.feed(d,b+v.x,S);
   }
   for(int i=int(save.size())-1;i>=0;--i){
    if(expired())return false;
    int b=base+i*S;auto& tail=*save[i];tries++;
    int result=tail.feed(d,b+G,L-b,Z_FINISH);
    if(good(tail,result)){ah=a;xh=v.x;bh=b;return true;}
   }
   high=base-S;
  }
  return false;
 }
 vector<Guess> rank(Stream& p,int a){
  vector<Guess> possible;
  for(int x=S;x<G;x+=S){
   if(expired())return {};
   Stream q(p.z);clones++;probes++;
   q.feed(d,a+x,L-a);
   int last=floor_grid(consumed(q));
   if(last>=a+S)possible.push_back({x,last});
  }
  sort(possible.begin(),possible.end(),[](Guess u,Guess v){
   if(u.last!=v.last)return u.last>v.last;
   return u.x<v.x;
  });
  return possible;
 }
 void run(){
  start=Timer::now();L=int(d.size())-G;out.resize(N+1);
  long long count=ph>L?0:1+(L-ph)/S;grid=count*(count-1)/2*(G/S-1);
  if(!grid)return;
  Stream first;first.start(out);
  stop_rc=first.feed(d,0,L);first_stop=consumed(first);
  int ceiling=min(floor_grid(first_stop),floor_grid(L)-S);
  // First pass: try the longest surviving first junctions, near both
  // failure locations. Second pass: revisit leftovers until budget expiry.
  const bool small=grid<=50000;
  const int top=6,near=24;
  for(int pass=small?1:0;pass<=1;pass++){
   for(int a=ceiling;a>=ph;a-=S){
    if(expired())return;
    Stream p;if(!prefix(p,a))continue;
    auto shortlist=rank(p,a);if(aborted)return;
    for(int i=0;i<int(shortlist.size());i++){
     Guess v=shortlist[i];
     if(!pass&&i>=top)break;
     int high=v.last,low=a+S;
     if(!pass)low=max(low,high-(near-1)*S);
     else if(!small&&i<top)high-=near*S;
     if(window(p,a,v,high,low)||aborted)return;
    }
   }
  }
 }
};
int main(int argc,char**argv){
 try{
  need(argc==7||argc==8,"baseline raw N crcHex G stride phase [milliseconds=500]");
  Search r;
  r.N=num(argv[2]);r.crc=num(argv[3],16);r.G=num(argv[4]);r.S=num(argv[5]);r.ph=num(argv[6]);r.budget=argc==8?int(num(argv[7])):500;
  ifstream f(argv[1],ios::binary|ios::ate);need(f.good()&&f.tellg()>=2&&f.tellg()<=24000000,"input");
  int m=int(f.tellg());
  need(0<=r.N&&r.N<=5000000&&r.S>=64&&r.S<=32768&&r.ph>=0&&r.ph<r.S&&r.G>=2*r.S&&r.G%r.S==0&&r.G<m&&m-r.G<=2000000&&r.budget>0&&r.budget<=60000,"range");
  r.d.resize(m);f.seekg(0);f.read(reinterpret_cast<char*>(r.d.data()),m);need(f.good(),"read");
  r.run();double ms=r.ms();
  cout<<setprecision(10)<<"{\"ms\":"<<ms<<",\"budget_ms\":"<<r.budget<<",\"aborted\":"<<(r.aborted?"true":"false")
      <<",\"scope\":\""<<(r.aborted?"budget":r.ah>=0?"first_hit":"grid_pruned")<<"\",\"grid\":"<<r.grid
      <<",\"first_stop\":"<<r.first_stop<<",\"first_status\":"<<r.stop_rc<<",\"prefixes\":"<<r.prefixes
      <<",\"probes\":"<<r.probes<<",\"tries\":"<<r.tries<<",\"clones\":"<<r.clones<<",\"hits\":[";
  if(r.ah>=0)cout<<"["<<r.ah<<","<<r.xh<<","<<r.bh<<"]";
  cout<<"]}\n";return 0;
 }catch(const exception&e){cerr<<e.what()<<"\n";return 2;}
}