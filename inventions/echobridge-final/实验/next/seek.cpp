// EB6.1: stock gzip decision plus optional certified rejection at a bit-level join.
// Pointer-free cache keys: only a single active Huffman table is cached at once.
// Never coalesce positive evidence: every possible survivor uses a full gzip check.
#include "codebook.hpp"
#include <unordered_map>
using I=int64_t;
constexpr int W=32768, G=4096, STEP=512*8, LIM=268435456;
enum{CUTS,TRIED,CUSTOM,FALL,REPLAY,INFLATED,DECODED,TOKENS,SUFFIX,SUFBYTES,PROBES,HITS,REUSED,REUSEN,REJECT,VALID,SAMEEND,REPLAYN,PEAK,NS};
struct Guard{
 z_stream z{};
 bool on=false;
 Guard()=default;
 Guard(const Guard&g)=delete;
 void init(){need(inflateInit2(&z,31)==Z_OK,"gzip");on=true;}
 void clone(Guard&parent){need(inflateCopy(&z,&parent.z)==Z_OK,"copy");on=true;}
 ~Guard(){if(on)inflateEnd(&z);}
};
struct T{
 int end;      // gzip end in bytes, zero for impossible, negative: incomplete through -end
 I needN;      // ISIZE minus remaining output; consulted only when end>0
};
struct Cached{int bit=-1;T t{};};
struct Point{int bit;I emitted;};
struct Filter{
 Bits b;
 int maxLeft,gap,span,n,mode,step;
 I* m;
 vector<Cached>memo;
 vector<Point>trace;
 unordered_map<int,T>tails;
 vector<unique_ptr<Guard>>pre;
 vector<array<int,3>>valid;
 B buf[65536];
 Filter(const B*d,int size,int l,int g,int s,int a,int jump,I*stats):maxLeft(l),gap(g),span(s),n(size),mode(a),step(jump*8),m(stats){
  b.v.assign(d,d+n);b.v.resize(n+16);b.limit=n*8;
  fill(m,m+NS,0);
  if(mode>=2)memo.resize(n/jump+3);
 }
 void replay(int c,int y){
  m[REPLAY]++;
  Guard t;t.clone(*pre[c/G]);auto&z=t.z;
  int stop=min(y+span,n);
  z.next_in=b.v.data()+y;z.avail_in=stop-y;
  I before=z.total_out;
  for(;;){
   z.next_out=buf;z.avail_out=sizeof(buf);int r=inflate(&z,Z_NO_FLUSH);
   if(z.total_out>LIM)break;
   if(r==Z_STREAM_END){
    int bytes=stop-int(z.avail_in)-y;
    if(bytes>0){valid.push_back({c,y,bytes});m[VALID]++;}
    break;
   }
   if(r!=Z_OK)break;
  }
  m[INFLATED]+=stop-int(z.avail_in)-y;m[DECODED]+=z.total_out-before;
 }
 // Following blocks are independent of earlier *values* for their lengths.
 // Supply a full dictionary as a permissive syntax oracle. This cannot certify a hit.
 T rest(int at,int bound,bool final){
  if(final){
   int p=(at+7)>>3;
   if(p+8>bound)return {-bound,0};
   return {p+8,u32(b.v.data()+p+4)};
  }
  if(mode>=2){
   auto it=tails.find(at);
   if(it!=tails.end()&&(it->second.end>=0||-it->second.end>=bound)){
    m[SAMEEND]++;return it->second;
   }
  }
  int p=(at+7)>>3;
  if(p>=bound)return {-bound,0};
  m[SUFFIX]++;
  Guard t;static const B zeros[W]={};
  need(inflateInit2(&t.z,-15)==Z_OK,"inflate");t.on=true;
  z_stream&z=t.z;
  need(inflateSetDictionary(&z,zeros,W)==Z_OK,"dict");
  if(at%8)need(inflatePrime(&z,8-at%8,b.v[at>>3]>>(at%8))==Z_OK,"prime");
  z.next_in=b.v.data()+p;z.avail_in=bound-p;T ans{-bound,0};
  for(;;){
   z.next_out=buf;z.avail_out=sizeof(buf);
   int r=inflate(&z,Z_NO_FLUSH);
   if(z.total_out>LIM){ans={0,0};break;}
   if(r==Z_STREAM_END){
    int end=bound-int(z.avail_in)+8;
    if(end<=bound)ans={end,I(u32(b.v.data()+end-4))-z.total_out};
    break;
   }
   if(r==Z_DATA_ERROR){ans={0,0};break;}
   if(r==Z_BUF_ERROR)break;
   need(r==Z_OK,"unexpected zlib state");
  }
  m[SUFBYTES]+=bound-int(z.avail_in)-p;
  if(mode>=2)tails[at]=ans;
  return ans;
 }
 void test(Block&h,bool final,int s,int c,int y,I initial){
  int bound=min(y+span,n);int pos=y*8-(c*8-s);
  need(pos>=0&&pos<=y*8&&y>=8&&c>=8&&c*8-s<=64,"crossing");
  m[CUSTOM]++;
  I emitted=0;
  T t{-bound,0};
  trace.clear();
  int next=((pos+step-1)/step)*step;
  bool seam=pos<y*8;
  while(pos<bound*8){
   if(mode>=2&&pos>=next&&!seam){
    int slot=pos/step;
    next=(slot+1)*step;
    auto &hit=memo[slot];
    m[PROBES]++;
    if(hit.bit==pos && (hit.t.end>=0||-hit.t.end>=bound)){
     m[HITS]++;t=hit.t;
     if(mode==4&&t.end>0)t.needN=I(u32(b.v.data()+t.end-4))-t.needN;
     if(t.end>0)m[REUSEN]++;else m[REUSED]++;
     break;
    }
    trace.push_back({pos,emitted});
   }
   Cmd cmd;
   if(seam){
    B tmp[8];memcpy(tmp,b.v.data()+y-8,8);
    memcpy(b.v.data()+y-8,b.v.data()+c-8,8);
    cmd=h.read(b,pos);memcpy(b.v.data()+y-8,tmp,8);
    // If the seam contains the end of a code rather than an
    // unresolved token, conservatively use the stock checker.
    if(pos<=y*8){m[FALL]++;replay(c,y);return;}
    seam=false;
   }else cmd=h.read(b,pos);
   m[TOKENS]++;
   if(pos>bound*8)break;
   if(cmd.sym<0){t={0,0};break;}
   if(cmd.sym==256){t=rest(pos,bound,final);break;}
   emitted+=cmd.len;
  }
  if(t.end>0)t.needN-=emitted;
  // Neither an arbitrary search limit nor an output-count mismatch is permanent failure.
  // Store incomplete proof with a physical bound; store positive proofs with an exact count.
  if(mode>=2&&(mode>=3||t.end<=0)){
   for(const auto&x:trace){
    auto &entry=memo[x.bit/step];
    I value=t.end>0?t.needN+x.emitted:0;
    if(mode==4&&t.end>0)value=I(u32(b.v.data()+t.end-4))-value;
    entry={x.bit,{t.end,value}};
   }
  }
  if(t.end<=0||t.end>bound||t.needN!=initial){m[REJECT]++;return;}
  m[REPLAYN]++;replay(c,y);
 }
 void dispatch(int cut,Block*ph=nullptr,bool last=false,int start=0,I total=0){
  m[CUTS]++;
  int hi=min(n-1,cut+gap);hi-=hi%G;
  for(int y=hi;y>cut;y-=G){
   m[TRIED]++;
   if(!ph){m[FALL]++;replay(cut,y);}
   else test(*ph,last,start,cut,y,total);
  }
 }
 void all(){
  Guard base;base.init();auto &z=base.z;
  pre.resize(maxLeft/G+1);
  int reach=0;bool stop=false;
  for(int c=G;c<=maxLeft&&c<n;c+=G){
   z.next_in=b.v.data()+c-G;z.avail_in=G;
   do{
    z.next_out=buf;z.avail_out=sizeof(buf);int r=inflate(&z,Z_NO_FLUSH);
    if(r!=Z_OK||z.total_out>LIM){stop=true;break;}
   }while(z.avail_in);
   if(stop)break;
   pre[c/G]=make_unique<Guard>();pre[c/G]->clone(base);reach=c;
  }
  int c=G;
  // Header length from the gzip format. Header CRC and whole-file CRC stay with zlib.
  if(mode&&reach){
   int p=10;int flags=b.v[3];
   if(flags&4)p+=2+b.v[10]+256*b.v[11];
   for(int f:{8,16})if(flags&f){while(p<reach&&b.v[p])p++;p++;}
   if(flags&2)p+=2;
   int pos=p*8;I total=0;
   while(c<=reach&&pos<reach*8){
    if(pos+3>b.limit)break;
    bool fin=b.get(pos,1);Block h;h.type=b.get(pos,2);
    if(h.type==0){
     pos=(pos+7)&~7;
     if(pos+32>b.limit)break;
     int len=b.get(pos,16);
     if((len^65535)!=b.get(pos,16))break;
     pos+=len*8;total+=len;
     while(c<=reach&&c*8<=pos){dispatch(c);c+=G;}
    }else if(h.type<=2){
     try{h.table(b,pos);}catch(const runtime_error&){break;}
     fill(memo.begin(),memo.end(),Cached{});
     while(c<=reach&&c*8<pos){dispatch(c);c+=G;}
     while(c<=reach&&pos<=reach*8){
      int s=pos;auto cmd=h.read(b,pos);
      if(c*8==s||(s<c*8&&pos>c*8)){
       dispatch(c,&h,fin,s,total);c+=G;
      }
      if(cmd.sym<0){fin=true;break;}
      if(cmd.sym==256)break;
      total+=cmd.len;
     }
    }else break;
    if(fin)break;
   }
  }
  while(c<=reach){dispatch(c);c+=G;}
  m[PEAK]=memo.size()*sizeof(Cached)+trace.capacity()*sizeof(Point)+tails.size()*sizeof(pair<int,T>);
 }
};
extern "C" __declspec(dllexport)
int seek6(const B*d,int n,int left,int gap,int span,int mode,int step,I*stats,int*out,int room){
 if(!d||!stats||!out||n<20||n>134217728||left<G||left>1048576||left%G||gap<G||gap>67108864||
    span<8||span>33554432||mode<0||mode>4||step<32||step>8192||room<1)return -1;
 try{
  Filter f(d,n,left,gap,span,mode,step,stats);f.all();
  int k=int(f.valid.size());if(k>room)return -2;
  for(int i=0;i<k;i++)for(int j=0;j<3;j++)out[3*i+j]=f.valid[i][j];
  return k;
 }catch(...){return -3;}
}