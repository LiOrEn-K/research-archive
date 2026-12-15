// EB5. Equal columns never require a source label. Stop shadow calls as soon as
// its residual window has no live difference. Never use probe bytes as evidence.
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
  bool tail=b.get(pos,1);Block h;h.type=b.get(pos,2);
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
static inline U crc(const B*p,int n){return crc32(0,p,n);}
extern "C" __declspec(dllexport)
int project_set(const B*d,int size,int phase,int stop,int last,const B*hist,int k,int n,int mode,U*checks,B*windows,I*count,B*material){
 if(!d||!hist||!checks||!windows||!count||phase<0||phase>7||size<=0||size>24000000||stop>8*size||stop<=phase||
  (last!=0&&last!=1)||k<1||k>1024||n<0||n>4194304||mode<0||mode>8)return -1;
 try{
  // mode 0: one replay per history. 1: fixed twin probes. 2: generic last marker.
  // 3: early on variable columns only. 4: full-length probe, late filtering.
  // 5: full 16-bit marker decode; 6: sparse marker; 7: real + flip; 8: first feasible real pair.
  Bytes x(n+1);vector<Pair> cells;
  fill(count,count+8,0);
  auto publish=[&](int a,U check){
   checks[a]=check;
   if(!last){
    B*dest=windows+a*W;
    if(n<W)memcpy(dest,hist+a*W+n,W-n);
    memcpy(dest+max(0,W-n),x.data()+max(0,n-W),min(n,W));
   }
   if(material)memcpy(material+size_t(a)*n,x.data(),n);
  };
  if(!n){
   Reader empty(d,size,phase,stop,last,hist);empty.produce(x.data(),0,true);
   for(int i=0;i<k;i++)publish(i,0);
   count[0]=size;return 0;
  }
  if(!mode){
   for(int a=0;a<k;a++){
    Reader real(d,size,phase,stop,last,hist+a*W);real.produce(x.data(),n,true);
    publish(a,crc(x.data(),n));
   }
   count[0]=I(size)*k;count[1]=I(n)*k;count[7]=I(n)*k;
   return 0;
  }
  if(mode==6){
   Bytes v(W,0);for(int r=1;r<k;r++)for(int j=0;j<W;j++)v[j]|=(hist[j]!=hist[r*W+j]);
   custom(d,size,phase,stop,last,n,x.data(),cells,hist,v.data());count[0]=size;count[1]=n;
  }else if(mode==5){
   custom(d,size,phase,stop,last,n,x.data(),cells);
   count[0]=size;count[1]=n;
  }else{
   Bytes y(n+1),a(W),b(W),vary(W,1);
   bool priv=mode==3||mode==4||mode>=7;
   int deadline=priv?0:W;
   if(priv){
    fill(vary.begin(),vary.end(),0);
    for(int r=1;r<k;r++)for(int j=0;j<W;j++)vary[j]|=(hist[j]!=hist[r*W+j]);
    for(int j=0;j<W;j++)if(vary[j]){deadline=j+1;count[4]++;}
   }
   for(int j=0;j<W;j++){
    if(mode==3&&!vary[j]){a[j]=b[j]=hist[j];continue;}
    a[j]=B(j);b[j]=B((j>>8)+((j>>8)>=a[j]));
   }
   array<int,256> id{};
   if(mode>=7){
    id.fill(-1);
    // Condition: a real byte already identifies the whole nonconstant column.
    for(int j=0;j<W;j++)if(vary[j]){
     int &pos=id[hist[j]];
     if(pos<0)pos=j;
     else for(int t=1;t<k;t++)if(hist[t*W+j]!=hist[t*W+pos])return -4;
    }
    memcpy(a.data(),hist,W);
    if(mode==7){for(int j=0;j<W;j++)b[j]=hist[j]^(vary[j]?255:0);}
    else{
     int t=1;
     for(;t<k;t++){
      bool ok=true;
      for(int pos:id)if(pos>=0&&hist[t*W+pos]==hist[pos]){ok=false;break;}
      if(ok)break;
     }
     if(t==k)return -5;
     memcpy(b.data(),hist+t*W,W);
    }
   }
   Reader real(d,size,phase,stop,last,a.data());
   real.produce(x.data(),n,true);
   if(mode==4){
    // Remaining common markers beyond the variation deadline must be real.
    // Keep the existing A bytes for common columns only if they are literal.
    // Use a separate full fixed pair as the late-mask reference.
    deadline=n;
   }
   Reader shadow(d,size,phase,stop,last,b.data());
   if(mode==1)deadline=n;
   int seen=0;
   while(seen<min(n,deadline)){
    int to=min(n,deadline);shadow.produce(y.data(),to,to==n);
    for(int i=seen;i<to;i++)if(x[i]!=y[i]){
     int idx=mode>=7?id[x[i]]:x[i]+256*(y[i]-int(y[i]>x[i]));need(idx>=0&&idx<W,"bad code");
     if(vary[idx]){
      cells.emplace_back(i,idx);
      if(mode==2||mode==3||mode>=7)deadline=i+1+W;
     }else x[i]=hist[idx];
    }
    seen=to;count[6]++;
   }
   count[0]=size+(seen==0?0:(size-shadow.z.avail_in));
   count[1]=I(n)+seen;count[2]=seen;count[3]=seen==0?0:(size-shadow.z.avail_in);
  }
  count[5]=cells.size();
  int affected=cells.empty()?0:cells.back().first+1;
  U suffix=crc(x.data()+affected,n-affected);
  count[7]=n-affected+I(affected)*k;
  for(int r=0;r<k;r++){
   for(auto [j,i]:cells)x[j]=hist[r*W+i];
   U c=affected?crc32_combine(crc(x.data(),affected),suffix,n-affected):suffix;
   publish(r,c);
  }
  return 0;
 }catch(...){return -2;}
}