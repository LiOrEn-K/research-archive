// EB16: a certificate only relative to a supplied family of histories. No implicit file offsets.
#include "codebook.hpp"
#include <utility>
using I=int64_t;
using Pair=pair<int,int>;
constexpr int W=32768;
struct Reader{
 z_stream z{};
 int size,stop,last;
 Reader(const B*d,int n,int phase,int end,int eof,const B*hist):size(n),stop(end),last(eof){
  need(inflateInit2(&z,-15)==Z_OK,"zlib");
  inflateSetDictionary(&z,hist,W);
  if(phase)inflatePrime(&z,8-phase,d[0]>>phase);
  z.next_in=(B*)d+bool(phase);z.avail_in=n-bool(phase);
 }
 ~Reader(){inflateEnd(&z);}
 void produce(B*out,int to,bool finish){
  need(to>=int(z.total_out),"monotonic");
  z.next_out=out+z.total_out;z.avail_out=to-z.total_out+int(finish);
  for(;;){
   if(!finish&&to==int(z.total_out))return;
   int r=inflate(&z,Z_BLOCK);
   int pos=(size-z.avail_in)*8-(z.data_type&63);
   if(r==Z_STREAM_END){need(last&&to==int(z.total_out)&&!z.avail_in,"bad tail");return;}
   need(r==Z_OK&&pos<=stop&&int(z.total_out)<=to,"invalid data");
   if((z.data_type&128)&&pos==stop&&!last){need(to==int(z.total_out)&&!(z.data_type&64),"bad length");return;}
  }
 }
};
// Independent full substitution. Validated streams only (stock zlib is the validity oracle).
void custom(const B*d,int size,int phase,int end,int last,int n,B*buf,vector<Pair>&pairs,const B*base=nullptr,const B*vary=nullptr){
 Bits b;b.v.assign(d,d+size);b.v.resize(size+16);b.limit=end;
 vector<uint16_t>w(n);int o=0,pos=phase;
 while(pos<end){
  bool tail=b.get(pos,1);Block h{};h.type=b.get(pos,2);
  if(h.type==0){
   pos=(pos+7)&~7;int num=b.get(pos,16);
   need((num^65535)==b.get(pos,16)&&o+num<=n&&pos+8*num<=end,"stored");
   for(int i=0;i<num;i++)w[o++]=d[(pos>>3)+i];
   pos+=8*num;
  }else{
   need(h.type<3,"type");h.table(b,pos);
   for(;;){
    need(pos<end,"EOB");
    auto cmd=h.read(b,pos);need(cmd.sym>=0&&pos<=end,"code");
    if(cmd.sym==256)break;
    need(o+cmd.len<=n,"count");
    if(cmd.sym<256)w[o++]=cmd.sym;
    else for(int i=0;i<cmd.len;i++){
     int src=o-cmd.dist;
     w[o++]=(src<0)?((vary&&!vary[W+src])?base[W+src]:256+W+src):w[src];
    }
   }
  }
  if(tail){need(last&&(pos+7)/8==size,"EOF");break;}
  if(pos==end)need(!last,"missing final block");
 }
 need(o==n,"N");
 for(int j=0;j<n;j++){
  buf[j]=B(w[j]);
  if(w[j]>=256)pairs.emplace_back(j,w[j]-256);
 }
}
// Both output buffers include one padding byte required by Reader.produce.
extern "C" __declspec(dllexport)
int bounds16(const B*d,int size,int phase,int stop,int last,const B*w,int k,int n,int m,B*lo,B*hi){
 if(!d||!w||!lo||!hi||phase<0||phase>7||size<=0||size>24000000||stop>8*size||stop<=phase||
  (last!=0&&last!=1)||k<1||k>1024||n<0||n>4194304||m<0||m>4)return -1;
 try{
  if(m==0){
   Bytes x(n+1);
   for(int i=0;i<k;i++){
    Reader real(d,size,phase,stop,last,w+i*W);real.produce(x.data(),n,true);
    if(!i){memcpy(hi,x.data(),n);memcpy(lo,x.data(),n);}
    else for(int j=0;j<n;j++){lo[j]&=x[j];hi[j]|=x[j];}
   }
   return 0;
  }
  Bytes a(w,w+W),b(a);
  for(int i=1;i<k;i++)for(int j=0;j<W;j++){a[j]&=w[i*W+j];b[j]|=w[i*W+j];}
  if(m==1){ // exact bit envelope on two raw stock byte streams
   Reader l(d,size,phase,stop,last,a.data());l.produce(lo,n,true);
   Reader r(d,size,phase,stop,last,b.data());r.produce(hi,n,true);
  }
  if(m==2){ // index probes followed by two lookups
   Bytes p(W),q(W);
   for(int i=0;i<W;i++){p[i]=B(i);q[i]=B((i>>8)+((i>>8)>=p[i]));}
   Reader l(d,size,phase,stop,last,p.data());l.produce(lo,n,true);
   Reader r(d,size,phase,stop,last,q.data());r.produce(hi,n,true);
   for(int i=0;i<n;i++)if(lo[i]!=hi[i]){
    int t=lo[i]+256*(hi[i]-(hi[i]>lo[i]));
    if(t<0||t>=W)return -4;
    lo[i]=a[t];hi[i]=b[t];
   }
  }
  if(m==3){ // exact marker per output, as in ordinary symbolic DEFLATE
   vector<Pair> pairs;
   custom(d,size,phase,stop,last,n,lo,pairs);
   memcpy(hi,lo,n);
   for(const auto&e:pairs){lo[e.first]=a[e.second];hi[e.first]=b[e.second];}
  }
  if(m==4){ // fused direct bound propagation; no marker or pair list
   Bits input;input.v.assign(d,d+size);input.v.resize(size+16);input.limit=stop;
   int pos=phase,o=0;
   while(pos<stop){
    bool tail=input.get(pos,1);Block h{};h.type=input.get(pos,2);
    if(h.type==0){
     pos=(pos+7)&~7;int num=input.get(pos,16);
     need((num^65535)==input.get(pos,16)&&o+num<=n&&pos+8*num<=stop,"stored");
     memcpy(lo+o,d+(pos>>3),num);memcpy(hi+o,d+(pos>>3),num);
     pos+=8*num;o+=num;
    }else{
     need(h.type<3,"type");h.table(input,pos);
     for(;;){
      need(pos<stop,"EOB");
      auto cmd=h.read(input,pos);need(cmd.sym>=0&&pos<=stop,"code");
      if(cmd.sym==256)break;
      need(o+cmd.len<=n,"count");
      if(cmd.sym<256){lo[o]=hi[o]=cmd.sym;o++;}
      else for(int i=0;i<cmd.len;i++,o++){
       int src=o-cmd.dist;
       if(src<0){lo[o]=a[W+src];hi[o]=b[W+src];}
       else{lo[o]=lo[src];hi[o]=hi[src];}
      }
     }
    }
    if(tail){need(last&&(pos+7)/8==size,"EOF");break;}
    if(pos==stop)need(!last,"missing final block");
   }
   need(n==o,"output length");
  }
  return 0;
 }catch(...){return -2;}
}
// Compare every possible pair of real histories, using each output position's
// multiplicity after removing constant positions. This oracle is not an engine.
extern "C" __declspec(dllexport)
int pair16(const B*d,int size,int phase,int stop,int last,const B*w,int k,int n,I*stat){
 try{
  vector<Pair> pairs;Bytes x(n+1);
  custom(d,size,phase,stop,last,n,x.data(),pairs);
  vector<int> freq(W);
  for(const auto&e:pairs)freq[e.second]++;
  vector<int> active;
  fill(stat,stat+13,0);stat[0]=pairs.size();
  auto pop=[](unsigned c){int n=0;for(;c;c&=c-1)n++;return n;};
  int bits[256];for(int i=0;i<256;i++)bits[i]=pop(i);
  for(int j=0;j<W;j++)if(freq[j]){
   int lo=255,hi=0;
   for(int i=0;i<k;i++){lo&=w[i*W+j];hi|=w[i*W+j];}
   if(lo!=hi){
    active.push_back(j);stat[1]+=freq[j];stat[2]+=freq[j]*bits[hi^lo];
    if((hi^lo)!=255)stat[3]+=freq[j];
   }
  }
  stat[4]=active.size();
  for(int r=0;r<k;r++)for(int t=r+1;t<k;t++){
   I c=0,bc=0;
   for(int j:active){
    int m=w[r*W+j]^w[t*W+j];
    c+=(m!=0)*freq[j];bc+=bits[m]*freq[j];
   }
   if(r==0&&t==1){stat[5]=c;stat[6]=bc;}
   stat[7]=max(stat[7],c);stat[8]=max(stat[8],bc);
   stat[9]+=(c==stat[1]);stat[10]+=(bc==stat[2]);stat[11]++;
  }
  stat[12]=n-stat[1];
  return 0;
 }catch(...){return -3;}
}