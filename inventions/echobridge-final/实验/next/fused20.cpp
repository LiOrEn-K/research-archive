// EB20. Projections on a validated raw DEFLATE tail and complete history windows.
// Codebook.hpp is required only for the independent one-pass parser CONTROL.
#include "codebook.hpp"
using I=int64_t;
struct Event{U cut,off,n,crc;B data[32768];};
static_assert(sizeof(Event)==32784);
constexpr int W=32768,CH=16384;
static U inv(U v){U a=v>>31;return ((v^(a?0xedb88320u:0))<<1)|a;}
struct Z{
 z_stream z{};bool open=false;bool end=false;
 ~Z(){if(open)inflateEnd(&z);}
 void init(const B*d,int n,int phase,const B*dict){
  need(inflateInit2(&z,-15)==Z_OK,"init");open=true;
  need(inflateSetDictionary(&z,dict,W)==Z_OK,"history");
  if(phase)need(inflatePrime(&z,8-phase,d[0]>>phase)==Z_OK,"prime");
  z.next_in=(B*)d+bool(phase);z.avail_in=n-bool(phase);
 }
 void get(B*dest,int count,bool finish){
  z.next_out=dest;z.avail_out=count+finish;
  while(z.avail_out){
   int rc=inflate(&z,Z_NO_FLUSH);
   if(rc==Z_STREAM_END){end=true;break;}
   need(rc==Z_OK,"decode");
  }
  need(z.avail_out==unsigned(finish)&&end==finish&&(!finish||!z.avail_in),"exact end");
 }
};
struct Fold{
 B*lo;B*hi;int n,pos=0;
 vector<B>a,b;
 vector<U> weights;
 U inverse[256],seed,op,rest=0;
 int marks=0,filled=0;
 B buf[CH];
 Fold(B*L,B*H,int N):lo(L),hi(H),n(N),a(W,255),b(W,0),weights(W){
  for(U j=0;j<256;j++){U v=j<<24;for(int t=0;t<8;t++)v=inv(v);inverse[j]=v;}
  op=crc32_combine_gen(n);
  seed=crc32_combine_op(1,0,op);
 }
 void flush(){if(filled){rest=crc32(rest,buf,filled);filled=0;}}
 inline void emit(int symbol){
  need(pos<n,"too many");
  if(symbol<256){lo[pos]=hi[pos]=B(symbol);buf[filled]=B(symbol);}
  else{
   const int p=symbol-256;need(p<W,"non-diagonal");
   weights[p]^=seed;lo[pos]=a[p];hi[pos]=b[p];buf[filled]=0;++marks;
  }
  seed=(seed<<8)^inverse[seed>>24];pos++;
  if(++filled==CH)flush();
 }
 void twin(const B*d,int size,int phase){
  Z left,right;
  Bytes p(W),q(W),x(CH+1),y(CH+1);
  for(int i=0;i<W;i++){p[i]=B(i);q[i]=B((i>>8)+((i>>8)>=p[i]));}
  left.init(d,size,phase,p.data());right.init(d,size,phase,q.data());
  while(pos<n){
   int len=min(CH,n-pos);bool final=pos+len==n;
   left.get(x.data(),len,final);right.get(y.data(),len,final);
   for(int i=0;i<len;i++){
    int h=x[i],l=y[i];
    emit(h==l?h:(256+h+256*(l-int(l>h))));
   }
  }
 }
 void manual(const B*d,int size,int phase){
  Bits s;s.v.assign(d,d+size);s.v.resize(size+16);s.limit=size*8;
  vector<uint16_t> ring(W);for(int j=0;j<W;j++)ring[j]=256+j;
  auto send=[&](int x){ring[pos&(W-1)]=uint16_t(x);emit(x);};
  int t=phase;bool fin=false;
  while(!fin){
   fin=s.get(t,1);Block h{};h.type=s.get(t,2);
   if(!h.type){
    t=(t+7)&~7;int num=s.get(t,16);
    need(s.get(t,16)==(num^65535)&&t+8*num<=s.limit,"stored");
    for(int j=0;j<num;j++)send(d[(t>>3)+j]);
    t+=num*8;
   }else{
    need(h.type<3,"type");h.table(s,t);
    while(true){
     auto m=h.read(s,t);need(m.sym>=0&&t<=s.limit,"bad command");
     if(m.sym==256)break;
     if(m.sym<256)send(m.sym);
     else for(int u=0;u<m.len;u++)send(ring[(pos+W-m.dist)&(W-1)]);
    }
   }
  }
  need((t+7)/8==size,"unused");
 }
};
extern "C" __declspec(dllexport)
int fused(const B*d,int size,int phase,int n,const B*events,int k,int mode,U*result,I*counts,B*lo,B*hi){
 if(!d||size<=0||size>67108864||phase<0||phase>7||n<1||n>16777216||!events||k<1||mode<0||mode>3||!result||!counts||!lo||!hi)return -1;
 try{
  auto now=[](){return chrono::steady_clock::now();};
  auto elapsed=[](auto a,auto b){return chrono::duration_cast<chrono::nanoseconds>(b-a).count();};
  auto start=now();
  const Event*ev=reinterpret_cast<const Event*>(events);
  Fold f(lo,hi,n);
  for(int i=0;i<k;i++)for(int j=0;j<W;j++){f.a[j]&=ev[i].data[j];f.b[j]|=ev[i].data[j];}
  auto compressed=now();
  if(mode&1)f.manual(d,size,phase);else f.twin(d,size,phase);
  need(f.seed==1&&f.pos==n,"coefficient");f.flush();
  auto coded=now();
  vector<int> indices;for(int j=0;j<W;j++)if(f.weights[j])indices.push_back(j);
  bool wide=mode>=2;
  int block=wide?256:32;
  vector<U> ops(indices.size()*block);
  for(size_t i=0;i<indices.size();i++){
   U*m=ops.data()+i*block;U a=f.weights[indices[i]];
   for(int part=0;part<(wide?1:2);part++){
    m[0]=0;
    for(int bit=1;bit<(wide?256:16);bit*=2){
     for(int j=0;j<bit;j++)m[j+bit]=m[j]^a;
     a=inv(a);
    }
    if(!wide)m+=16;
   }
  }
  auto prepared=now();
  for(int i=0;i<k;i++){
   U v=crc32_combine_op(ev[i].crc,f.rest,f.op);
   if(wide)for(size_t j=0;j<indices.size();j++)v^=ops[256*j+ev[i].data[indices[j]]];
   else for(size_t j=0;j<indices.size();j++){
    B x=ev[i].data[indices[j]];v^=ops[32*j+(x&15)]^ops[32*j+16+(x>>4)];
   }
   result[i]=v;
  }
  counts[0]=f.marks;counts[1]=indices.size();counts[2]=ops.size()*sizeof(U);
  counts[3]=elapsed(start,compressed);counts[4]=elapsed(compressed,coded);
  counts[5]=elapsed(coded,prepared);counts[6]=elapsed(prepared,now());
  return 0;
 }catch(...){return -2;}
}