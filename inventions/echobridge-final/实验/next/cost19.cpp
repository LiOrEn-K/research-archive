// Fixed-tail CRC and relative-coordinate unanimity over a private event trace.
#include "../envelope16.cpp"
struct Event { U cut,off,n,crc;B data[32768];};
static_assert(sizeof(Event)==32784);
// Step one bit right in the reflected CRC representation and its exact inverse.
static U shift1(U v){return (v>>1)^((v&1)?0xedb88320u:0);}
static U undo1(U v){U a=v>>31;return ((v^(a?0xedb88320u:0))<<1)|a;}
static U step8(U v){for(int j=0;j<8;j++)v=shift1(v);return v;}
extern "C" __declspec(dllexport)
int transfer(const B*d,int z,int phase,int n,const B*events,int k,int mode,U*vec,I*counts,B*lo,B*hi){
 if(!d||z<1||z>67108864||phase<0||phase>=8||n<1||n>16777216||!events||k<1||!vec||!counts||!lo||!hi||mode<0||mode>4)return -1;
 try{
  auto now=[](){return chrono::steady_clock::now();};auto start=now();
  const Event*ev=reinterpret_cast<const Event*>(events);
  vector<Pair> pairs; Bytes buf(n+1);
  if(mode==1||mode==3){
   custom(d,z,phase,z*8,true,n,buf.data(),pairs);
   for(auto [j,s]:pairs)buf[j]=0;
  }else{
   Bytes p(W),q(W),second(n+1);
   for(int i=0;i<W;i++){p[i]=B(i);q[i]=B((i>>8)+((i>>8)>=p[i]));}
   Reader l(d,z,phase,z*8,1,p.data());l.produce(buf.data(),n,true);
   Reader r(d,z,phase,z*8,1,q.data());r.produce(second.data(),n,true);
   for(int j=0;j<n;j++)if(buf[j]!=second[j]){
    int s=buf[j]+256*(second[j]-(second[j]>buf[j]));
    need(s>=0&&s<W,"address");pairs.emplace_back(j,s);buf[j]=0;
   }
  }
  counts[0]=pairs.size();
  auto mstart=now();
  U base=crc32(0,buf.data(),n);
  U op=crc32_combine_gen(n);
  vector<U> coeff(W);vector<B> used(W);
  U g=step8(1);int next=n-1;
  U table[256];for(int i=0;i<256;i++)table[i]=step8(i);
  for(auto p=pairs.rbegin();p!=pairs.rend();++p){
   while(next>p->first){g=table[g&255]^(g>>8);next--;}
   used[p->second]=1;coeff[p->second]^=g;
  }
  vector<int>src;
  for(int j=0;j<W;j++)if(coeff[j])src.push_back(j);
  counts[1]=src.size();
  vector<array<U,32>>T(src.size());
  for(size_t i=0;i<src.size();i++){
   auto&t=T[i];U a=coeff[src[i]];
   for(int b=0;b<2;b++){
    t[16*b]=0;
    for(int bit=1;bit<16;bit*=2){
     for(int j=0;j<bit;j++)t[16*b+j+bit]=t[16*b+j]^a;
     need(shift1(undo1(a))==a,"inverse");a=undo1(a);
    }
   }
  }
  vector<array<U,256>>wide;
  if(mode>=3){
   wide.resize(src.size());
   for(size_t i=0;i<src.size();++i)for(int c=0;c<256;c++)wide[i][c]=T[i][c&15]^T[i][16+(c>>4)];
  }
  auto after=now();
  // All candidates retain their individual prefix CRC values even for identical windows.
  for(int i=0;i<k;i++){
   U v=crc32_combine_op(ev[i].crc,base,op);
   if(mode==2){
    B*arr=buf.data();
    for(auto [j,s]:pairs)arr[j]=ev[i].data[s];
    v=crc32(ev[i].crc,arr,n);
   }else if(mode>=3){
    for(size_t j=0;j<src.size();j++)v^=wide[j][ev[i].data[src[j]]];
   }else{
    for(size_t j=0;j<src.size();j++){
     B c=ev[i].data[src[j]];
     v^=T[j][c&15]^T[j][16+(c>>4)];
    }
   }
   vec[i]=v;
  }
  auto stop=now();
  vector<B> lower(W,255),upper(W);
  for(int i=0;i<k;i++)for(int p=0;p<W;p++){lower[p]&=ev[i].data[p];upper[p]|=ev[i].data[p];}
  if(mode==1||mode==3){
   memcpy(lo,buf.data(),n);memcpy(hi,buf.data(),n);
   for(auto [j,s]:pairs){lo[j]=lower[s];hi[j]=upper[s];}
  }else{
   Reader l(d,z,phase,z*8,1,lower.data());l.produce(lo,n,true);
   Reader r(d,z,phase,z*8,1,upper.data());r.produce(hi,n,true);
  }
  int u=0,changing=0;
  for(int j=0;j<W;j++)if(used[j]){u++;changing+=lower[j]!=upper[j];}
  counts[2]=u;counts[3]=changing;counts[4]=src.size()*(mode>=3?sizeof(wide[0]):sizeof(T[0]));
  auto ns=[](auto a,auto b){return chrono::duration_cast<chrono::nanoseconds>(b-a).count();};
  counts[5]=ns(start,mstart);counts[6]=ns(mstart,after);counts[7]=ns(after,stop);counts[8]=ns(stop,now());
  return 0;
 }catch(...){return -4;}
}