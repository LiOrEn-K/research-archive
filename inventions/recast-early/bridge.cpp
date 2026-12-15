// LZ cut basis for sealed, public single-member samples. 0 denotes a fixed byte.
// Reuse the existing bit decoder; no saved data from the erased interval.
#include "codebook.hpp"
#include <algorithm>
#include <tuple>
constexpr int CAP=33554432;
using Mat=array<U,8>;
static inline U advance_bit(U c){return (c>>1)^((c&1)?0xedb88320u:0);}
static inline U advance_octet(U c){for(int i=0;i<8;i++)c=advance_bit(c);return c;}
static inline U apply8(const Mat &m,int v){
 U ans=0;for(int k=0;v;v>>=1,k++)if(v&1)ans^=m[k];return ans;
}
struct Row{U key;int dist;};
struct Word{int t,l,d;};
extern "C" __declspec(dllexport)
int project(const B*hist,int size,U c0,const B*tail,int nt,int skip,int last,
 const B*lit,const B*dis,const Word*seq,int k,int outlen,U target,int totalbits,
 int* answers,int cap,long long* stats){
 if(!hist||!tail||!lit||!dis||!seq||!answers||!stats||size<1||size>32768||nt<1||nt>CAP||skip<0||skip>47||last<0||last>1||k<1||k>4097||outlen<1||outlen>CAP||cap<1||cap>65536||totalbits<1||totalbits>56)return -1;
 try{
  fill(stats,stats+12,0);
  int bases[2]{},lengths[2]{},at[2]{},root=0,nlabels=1;
  int n=0;
  for(int i=0;i<k;i++){
   auto u=seq[i];
   if(u.l<1||u.l>258)return -1;
   if(u.d==-1){
    if(root==2||u.l<3)return -1;
    bases[root]=nlabels;lengths[root]=u.l;at[root]=n;nlabels+=u.l;root++;
   }else if(u.d==0?(u.t<0||u.t>=256||u.l!=1):(u.d<1||u.d>min(32768,size+n)))return 0;
   n+=u.l;
  }
  if(!root||n>outlen)return 0;
  Bits bits;bits.v.assign(tail,tail+nt);bits.v.resize(nt+16);bits.limit=nt*8;
  Block h{};h.type=2;h.L.assign(lit,lit+288);h.D.assign(dis,dis+32);
  h.hx.build(h.L);h.hy.build(h.D);
  vector<Word> later;
  int pos=skip;bool fin=last;
  while(true){
   if(h.type==0){
    pos=(pos+7)&~7;int len=bits.get(pos,16);if((len^bits.get(pos,16))!=65535||len>outlen-n)return 0;
    for(int j=0;j<len;j++)later.push_back({bits.get(pos,8),1,0});n+=len;
   }else{
    while(true){
     if(pos>=bits.limit)return 0;
     Cmd t=h.read(bits,pos);
     if(pos>bits.limit||t.sym<0)return 0;
     if(t.sym==256)break;
     if(t.dist>min(32768,size+n)||t.len>outlen-n)return 0;
     later.push_back({t.sym,t.len,t.dist});n+=t.len;
    }
   }
   if(fin)break;
   fin=bits.get(pos,1);h.type=bits.get(pos,2);
   if(h.type==3)return 0;
   if(h.type)h.table(bits,pos);
  }
  if((pos+7)/8!=nt||n!=outlen)return 0;
  stats[0]=1;stats[1]=root;
  vector<B> out(hist,hist+size);vector<unsigned short> tag(size,0);int fresh=1;
  out.reserve(size+n);tag.reserve(size+n);
  auto put=[&](Word u){
   if(u.d==0){out.push_back(B(u.t));tag.push_back(0);return;}
   for(int j=0;j<u.l;j++){
    if(u.d==-1){out.push_back(0);tag.push_back(fresh++);}
    else{
     int a=int(out.size())-u.d;
     out.push_back(out[a]);tag.push_back(tag[a]);
    }
   }
  };
  for(int i=0;i<k;i++)put(seq[i]);
  int edge=int(out.size());
  for(auto w:later)put(w);
  if(int(out.size())!=size+n||fresh!=nlabels)return -1;
  U needcrc=target^crc32(c0,out.data()+size,n);
  vector<Mat> wt(nlabels,Mat{});Mat cur{};
  for(int j=0;j<8;j++)cur[j]=U(1)<<j;
  int through=out.size()-1;
  while(through>=edge&&!tag[through])--through;
  stats[10]=max(0,through-edge+1);
  // A final unchanged run can be passed with one polynomial shift.
  int drop=int(out.size())-1-through;
  if(drop)for(U &x:cur)x=crc32_combine(x,0,drop);
  for(int j=through;j>=size;j--){
   for(int l=0;l<8;l++)cur[l]=advance_octet(cur[l]);
   int id=tag[j];if(!id)continue;
   stats[2]++;if(j>=edge)stats[3]++;
   for(int l=0;l<8;l++)wt[id][l]^=cur[l];
  }
  // Index the actual historical sources. Distances are never sampled.
  array<vector<Row>,29> opts[2];
  for(int q=0;q<root;q++){
   bool needed[29]={};
   for(int z=0;z<30;z++){
    if(!dis[z])continue;
    int e=max(0,z/2-1);int w=dis[z]+e;
    if(db[z]>size+at[q]||db[z]+(1<<e)-1<at[q]+lengths[q])continue;
    needed[w]=true;
   }
   for(int w=1;w<=28;w++)if(needed[w]){
    int other=totalbits-w;
    if(root==1){if(other)continue;}
    else{
     bool viable=false;
     for(int z=0;z<30;z++)if(dis[z]&&dis[z]+max(0,z/2-1)==other)viable=true;
     if(!viable)continue;
    }
    for(int z=0;z<30;z++){
     int e=max(0,z/2-1);
     if(!dis[z]||w!=dis[z]+e)continue;
     int start=max(db[z],at[q]+lengths[q]);
     int end=min({32768,size+at[q],db[z]+(1<<e)-1});
     if(start>end)continue;
     vector<array<U,256>> tab(lengths[q]);
     for(int j=0;j<lengths[q];j++){
      auto&a=tab[j];a[0]=0;
      for(int t=0;t<8;t++)for(int j2=0;j2<(1<<t);j2++)a[j2+(1<<t)]=a[j2]^wt[bases[q]+j][t];
     }
     for(int d=start;d<=end;d++){
      U v=0;int s=size+at[q]-d;
      for(int j=0;j<lengths[q];j++)v^=tab[j][hist[s+j]];
      opts[q][w].push_back({v,d});
     }
    }
   }
  }
  if(root==1)opts[1][0].push_back({0,0});
  int found=0;
  for(int i=1;i<=28;i++){
   int j=totalbits-i;if(j<0||j>28)continue;
   auto &a=opts[0][i];auto&b=opts[1][j];
   if(a.empty()||b.empty())continue;
   stats[4]+=(long long)a.size()*b.size();stats[5]+=a.size()+b.size();stats[6]++;
   unordered_multimap<U,int> index;index.reserve(b.size());
   for(auto r:b)index.emplace(r.key,r.dist);
   for(auto r:a){
    auto v=index.equal_range(r.key^needcrc);
    for(auto z=v.first;z!=v.second;z++){
     if(found<cap){answers[2*found]=r.dist;answers[2*found+1]=z->second;}
     found++;
    }
   }
  }
  stats[7]=found;stats[8]=needcrc;stats[9]=nlabels-1;stats[11]=edge-size;
  return found<=cap?found:-2;
 }catch(const runtime_error&){return 0;}catch(...){return -1;}
}
