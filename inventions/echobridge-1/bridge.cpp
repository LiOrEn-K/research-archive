// EchoBridge. Input is ONE raw DEFLATE stream. Read-only start-to-finish.
// No payload is executed or written. Compile with GNU C++17 and zlib.
#include <algorithm>
#include <array>
#include <unordered_map>
#include <memory>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iostream>
#include <chrono>
#include <stdexcept>
#include <vector>
#include <zlib.h>
using namespace std;
using U=uint32_t;using B=uint8_t;using Bytes=vector<B>;
void need(bool b,const char*msg){if(!b)throw runtime_error(msg);}
U u32(const B*p){U w;memcpy(&w,p,4);return w;}

const int lb[]={3,4,5,6,7,8,9,10,11,13,15,17,19,23,27,31,35,43,51,59,67,83,99,115,131,163,195,227,258};
const int le[]={0,0,0,0,0,0,0,0,1,1,1,1,2,2,2,2,3,3,3,3,4,4,4,4,5,5,5,5,0};
const int db[]={1,2,3,4,5,7,9,13,17,25,33,49,65,97,129,193,257,385,513,769,1025,1537,2049,3073,4097,6145,8193,12289,16385,24577};
struct Bits{
 Bytes v;int limit;
 U peek(int pos) const{return u32(v.data()+(pos>>3))>>(pos&7);}
 int get(int &pos,int n) const{need(pos>=0&&pos+n<=limit,"unexpected end");int w=peek(pos)&((1u<<n)-1);pos+=n;return w;}
};
struct H{
 array<uint16_t,32768> m;
 int mask=0,width=0;
 void build(const vector<int>&lens, bool codeTree=false){
  int n[16]={},k[16]={};int mx=0;
  for(int l:lens)if(l){n[l]++;mx=max(mx,l);}
  width=mx;mask=(1<<mx)-1;fill(m.begin(),m.begin()+mask+1,0);
  for(int j=1;j<=mx;j++){k[j]=(k[j-1]+n[j-1])*2;need(n[j]+k[j]<=(1<<j),"invalid huffman");}
  need(mx?((k[mx]+n[mx]==(1<<mx))||(!codeTree&&mx==1)):!codeTree,"incomplete tree");
  for(int i=0;i<(int)lens.size();i++)if(lens[i]){
   int l=lens[i],a=k[l]++,b=0;for(int j=0;j<l;j++){b=2*b+(a&1);a>>=1;}
   for(int x=b;x<=mask;x+=1<<l)m[x]=(i+1)*16+l;
  }
 }
 inline int read(const Bits&b,int &pos)const{int w=m[b.peek(pos)&mask];pos+=w?(w&15):width;return (w>>4)-1;}
};

struct Cmd{int len,dist,sym;};
struct Block{
 int type,first,after,p,q;vector<int> L,D;
 H hx,hy;
 void table(const Bits&b,int&pos){
  if(type==1){
   L.resize(288);for(int i=0;i<288;i++)L[i]=i<144?8:i<256?9:i<280?7:8;D.assign(32,5);
  }else{
   int a=b.get(pos,5)+257,d=b.get(pos,5)+1,h=b.get(pos,4)+4;
   need(a<=286 && d<=30,"alphabet");
   int order[19]={16,17,18,0,8,7,9,6,10,5,11,4,12,3,13,2,14,1,15};vector<int>cl(19),z;
   for(int i=0;i<h;i++)cl[order[i]]=b.get(pos,3);
   hx.build(cl,true);
   while(int(z.size())<a+d){
    need(pos<b.limit,"codebook");int v=hx.read(b,pos);need(v>=0&&v<19,"code");
    if(v<16)z.push_back(v);
    else{
     need(v!=16||!z.empty(),"first repeat");
     int count=v==16?3+b.get(pos,2):v==17?3+b.get(pos,3):11+b.get(pos,7);
     int value=v==16?z.back():0;z.insert(z.end(),count,value);
    }
   }
   need((int)z.size()==a+d,"repeat overflow");L.assign(z.begin(),z.begin()+a);D.assign(z.begin()+a,z.end());
  }
  need(L[256]!=0,"missing EOB");hx.build(L);hy.build(D);
 }
 inline Cmd read(const Bits&b,int &pos)const{
  int c=hx.read(b,pos);if(c<257)return {1,0,c};
  if(c>285)return{0,0,-1};
  int id=c-257,ex=le[id],l=lb[id]+(b.peek(pos)&((1<<ex)-1));pos+=ex;
  int d=hy.read(b,pos);if((unsigned)d>=30)return{0,0,-1};
  ex=d<4?0:d/2-1;int dist=db[d]+(b.peek(pos)&((1<<ex)-1));pos+=ex;
  return{l,dist,c};
 }
};

static inline U shift(U x){return (x>>1)^(0xedb88320u&-(x&1u));}
static inline U dot(U a,U x){
 U y=0;for(int j=7;j>=0;--j){y^=a&-(x>>j&1u);a=shift(a);}return y;
}
static inline U roll(U x){for(int j=0;j<8;j++)x=shift(x);return x;}
struct Query{int pos,mask,q,start;Cmd mid;int sibling=-1;};
struct Fork{
 int parent=-1,child=-1,next=-1,query=-1,count=0,k=-1;Cmd edge={0,0,0};
};
// At the junction k: CRC of the reference prefix followed by this suffix.
// Each cell T[i] combines the direct CRC effect of i and all inherited copies.
// Retreat: xor every edge from high index to low. To return to the branch
// point, replay that very same operation in the opposite order. No slot is
// cleared. Keeping absolute coordinates avoids 32768-byte ring alias hazards.
struct Front{
 vector<U> T;U base=0;int k=0;
 void init(const Bytes&r){
  k=(int)r.size();base=crc32(0,r.data(),k);T.resize(k);
  U w=0xedb88320u;
  for(int j=k-1;j>=0;j--){T[j]=w;w=roll(w);}
 }
 inline void flip(int j,const Cmd&c,const Bytes&ref){
  U a=T[j];int v=ref[j]^(c.dist?ref[j-c.dist]:c.sym);
  if(v)base^=dot(a,v);
  if(c.dist)T[j-c.dist]^=a;
 }
 void back(Cmd c,const Bytes&ref){
  for(int x=0;x<c.len;x++)flip(--k,c,ref);
 }
 void undo(Cmd c,const Bytes&ref){
  for(int x=0;x<c.len;x++)flip(k++,c,ref);
 }
 U get(const Query&v,const Bytes&ref)const{
  U d=base;int h=v.mid.dist;
  need(k==v.start+v.mid.len,"junction mismatch");
  for(int i=k-1;i>=v.start;i--){
   int src=h?ref[v.start-h+(i-v.start)%h]:v.mid.sym;
   if(ref[i]!=src)d^=dot(T[i],ref[i]^src);
  }
  return d;
 }
};
struct Table:Block{
 int end=-1,last=0;
 void header(const Bits&b,int&pos){
  L.clear();D.clear();end=-1;
  last=b.get(pos,1);type=b.get(pos,2);need(type!=3,"reserved block");
  if(!type){
   pos=(pos+7)&~7;int n=b.get(pos,16);
   need((b.get(pos,16)^n)==65535,"bad stored length");
   end=pos+n*8;
  }else table(b,pos);
 }
 Cmd decode(const Bits&in,int&pos)const{
  if(type)return read(in,pos);
  if(pos==end)return {0,0,256};
  int v=in.peek(pos)&255;pos+=8;
  return {1,0,v};
 }
};
struct Step{int p;Cmd op;};
struct Engine{
 int N=0,M=0,L=0,gap=0,mode=0,stride=1,phase=0;
 U want=0;Bits front,tail;Bytes ref,out;
 Table active,tmp;
 vector<int>lookup,stamp,good;int label=0;double readms=0;
 unordered_map<int,int> nextblock;
 vector<Query> Q;
 vector<Fork> nodes;
 vector<Step> stack1,stack2;
 long long slow=0,calls=0,scored=0,rolled=0,emitted=0,naive=0,tries=0;
 long long forks=0,bridges=0,checked=0,header_calls=0,visits=0,live=0,roots=0;
 int height=0;bool acceptable(int i){return i>=0&&i<=L&&i%stride==phase;}
 // Reuse the decompressor prefix only for cuts touching block metadata.
 z_stream header{};int high=0;bool ready=false,closed=false;
 ~Engine(){if(ready)inflateEnd(&header);}
 void header_test(int pos){
  if(closed)return;
  need(pos>=high && pos<=L,"header order");
  if(!ready){
   need(inflateInit2(&header,-15)==Z_OK,"header init");ready=true;
   header.next_out=out.data();header.avail_out=N+1;
  }
  if(pos>high){
   header.next_in=front.v.data()+high;header.avail_in=pos-high;
   int rc=inflate(&header,Z_NO_FLUSH);high=pos;
   if(rc!=Z_OK||header.avail_in||header.total_out>(unsigned)N){closed=true;return;}
  }
  header_calls++;calls++;
  need(header_calls<500000,"header cap");
  z_stream t{};need(inflateCopy(&t,&header)==Z_OK,"header checkpoint");
  t.next_in=tail.v.data()+pos;t.avail_in=L-pos;
  int rc=inflate(&t,Z_FINISH);
  bool ok=rc==Z_STREAM_END&&int(t.total_in)==L&&int(t.total_out)==N&&crc32(0,out.data(),N)==want;
  inflateEnd(&t);
  if(ok)good.push_back(pos);
 }
 bool verify(int pos,U *actual=nullptr){
  need(pos>=0&&pos<=L,"cut outside range");
  need((calls-header_calls+1)*(1LL+L+N)<60000000000LL,"replay budget");
  calls++;z_stream u{};need(inflateInit2(&u,-15)==Z_OK,"init");
  u.next_out=out.data();u.avail_out=N+1;
  if(pos){u.next_in=front.v.data();u.avail_in=pos;}
  int rc=pos?inflate(&u,Z_NO_FLUSH):Z_OK;
  if(rc==Z_OK&&u.avail_in==0&&pos<L){
   u.next_in=front.v.data()+pos+gap;u.avail_in=L-pos;rc=inflate(&u,Z_FINISH);
  }
  bool full=rc==Z_STREAM_END&&u.total_in==(unsigned)L&&u.total_out==(unsigned)N;
  U checksum=full?crc32(0,out.data(),N):0;
  if(actual){*actual=checksum;if(!full){inflateEnd(&u);throw runtime_error("independent decoder rejects survivor");}}
  bool ok=full&&checksum==want;
  inflateEnd(&u);if(ok)good.push_back(pos);
  return ok;
 }
 int prepend(int parent,Cmd u){
  if(parent<0)return -1;
  int k=nodes[parent].k-u.len;if(k<u.dist)return -1;
  need(nodes.size()<5500000,"suffix memory cap");
  int id=nodes.size();nodes.push_back({parent,-1,-1,-1,0,k,u});
  return id;
 }
 // Once a later header is reached its physical offset determines the table.
 // Memoize both valid and invalid continuations without trusting a clean file.
 int suffix_block(int p){
  int ret=-1;stack2.clear();
  while(p<tail.limit){
   auto it=nextblock.find(p);if(it!=nextblock.end()){ret=it->second;break;}
   int st=p;stack2.push_back({st,{0,0,-2}});
   need(++visits<80000000,"work limit");
   try{tmp.header(tail,p);}catch(const runtime_error&){break;}
   int n=0;
   while(p<=tail.limit){
    need(++visits<80000000&&stack2.size()<5000000,"work limit");
    Cmd op=tmp.decode(tail,p);
    if(op.sym<0||p>tail.limit)goto done;
    if(op.sym==256){
     if(tmp.last){if(p>tail.limit-8)ret=0;goto done;}
     break;
    }
    n+=op.len;if(n>N)goto done;
    stack2.push_back({-1,op});
   }
   if(p>tail.limit)break;
  }
 done:
  for(auto i=stack2.rbegin();i!=stack2.rend();++i){
   if(i->p>=0)nextblock[i->p]=ret;
   else if(ret>=0)ret=prepend(ret,i->op);
  }
  return ret;
 }
 // Only materialize the union reachable from actual bridge queries.
 int suffix(int p){
  int ret=-1;stack1.clear();
  while(p<=tail.limit){
   if(stamp[p]==label){ret=lookup[p];break;}
   need(++visits<80000000 && stack1.size()<3000000,"syntax budget");
   int st=p;Cmd c=active.decode(tail,p);
   if(c.sym<0||p>tail.limit){stamp[st]=label;lookup[st]=-1;break;}
   if(c.sym==256){
    ret=active.last?(p>tail.limit-8?0:-1):suffix_block(p);
    stamp[st]=label;lookup[st]=ret;break;
   }
   stack1.push_back({st,c});
  }
  for(auto i=stack1.rbegin();i!=stack1.rend();++i){
   ret=prepend(ret,i->op);stamp[i->p]=label;lookup[i->p]=ret;
  }
  return ret;
 }
 void offer(int cut,int p,Cmd c){
  tries++;int h=ref.size();
  if(c.sym<0||c.dist>h||p>tail.limit)return;
  int v;
  if(c.sym==256){
   v=active.last?(p>tail.limit-8?0:-1):suffix_block(p);c={0,0,0};
  }else v=suffix(p);
  if(v<0||nodes[v].k!=h+c.len)return;
  auto&node=nodes[v];
  Q.push_back({cut,0,v,h,c,node.query});node.query=Q.size()-1;node.count++;
  naive+=N-node.k;bridges+=c.len;

 }
 void prefix(){
  int p=0;ref.reserve(N+258);
  while(p<tail.limit&&(int)ref.size()<=N){
   int a=p;bool valid=true;label++;need(label<50000,"block cap");
   try{active.header(front,p);}catch(const runtime_error&){valid=false;}
   int limit=valid?p:min(tail.limit,a+2300);
   for(int j=(a+7)/8;j*8<limit&&j<=L;j++)if(acceptable(j)){
    header_test(j);
   }
   if(!valid||p>tail.limit)break;
   while(p<=tail.limit&&(int)ref.size()<=N){
    int q=p;Cmd c=active.decode(front,q);
    for(int j=(p+7)/8;j<=L&&j*8<q;j++)if(acceptable(j)){
     if(p==j*8){offer(j,p,{0,0,0});continue;}
     // A DEFLATE command is at most 48 bits. Bytes across the splice form
     // exactly one bridge command. No second full archive is constructed.
     B keep[12];memcpy(keep,front.v.data()+j,12);
     memmove(front.v.data()+j,front.v.data()+j+gap,12);
     int u=p;Cmd ed=active.decode(front,u);
     memcpy(front.v.data()+j,keep,12);offer(j,u,ed);
    }
    if(c.sym<0||c.dist>(int)ref.size()||q>tail.limit)return;
    p=q;
    if(c.sym==256){if(active.last)return;break;}
    for(int j=0;j<c.len;j++)ref.push_back(c.dist?ref[ref.size()-c.dist]:B(c.sym));
   }
  }
 }
 void link(){
  // Parents are made first. Dead branches disappear before the reverse walk.
  for(int i=(int)nodes.size()-1;i>0;--i)if(nodes[i].count){
   auto&u=nodes[i];auto&w=nodes[u.parent];w.count+=u.count;
   u.next=w.child;w.child=i;live++;
  }
  for(auto&u:nodes)if(u.query>=0)roots++;
 }
 int walk(int n,Front&f,int d){
  height=max(height,d);
  while(true){
   auto&r=nodes[n];
   if(n){
    emitted+=r.edge.len;need(emitted<=800000000LL,"propagation budget");
    f.back(r.edge,ref);
   }
   need(f.k==r.k,"offset mismatch");
   for(int a=r.query;a>=0;a=Q[a].sibling){
    auto&v=Q[a];U val=f.get(v,ref);scored++;
    if(mode==3||val==want){
     U actual=0;bool ok=verify(v.pos,mode==3?&actual:nullptr);
     if(mode==3)need(actual==val,"CRC value mismatch");
     need(ok==(val==want),"CRC compared to independent inflate disagrees");checked++;
    }
   }
   if(r.child<0)return n;
   int h=r.child;
   for(int t=nodes[h].next;t>=0;t=nodes[t].next)if(nodes[t].count>nodes[h].count)h=t;
   for(int t=r.child;t>=0;t=nodes[t].next)if(t!=h){
    forks++;int k=f.k;U crc=f.base;
    if(mode==4){need((forks+1)*(1LL+N)<10000000000LL,"copy load cap");
     Front copy=f;walk(t,copy,d+1);
    }else{
     int v=walk(t,f,d+1);
     while(v!=n){auto&x=nodes[v];f.undo(x.edge,ref);rolled+=x.edge.len;v=x.parent;}
     need(f.k==k&&f.base==crc,"non-reversible branch");
    }
   }
   n=h;
  }
 }
 void run(const string&file,int size,U crc,int g,int method,int step,int start){
  auto readstart=chrono::steady_clock::now();ifstream in(file,ios::binary|ios::ate);need(in.good()&&in.tellg()>=3&&in.tellg()<=24000000,"input limit");
  M=(int)in.tellg();want=crc;N=size;gap=g;mode=method;stride=step;phase=start;
  need(N>=0&&N<=5000000&&g>0&&g<M&&M-g<=2000000&&method>=0&&method<=6,"input range");
  need(stride>=1&&stride<=2000000&&phase>=0&&phase<stride,"phase");
  L=M-g;front.v.resize(M+24);in.seekg(0);in.read((char*)front.v.data(),M);need(in.good(),"read");
  readms=chrono::duration<double,milli>(chrono::steady_clock::now()-readstart).count();
  front.limit=M*8;tail.limit=L*8;tail.v.assign(front.v.begin()+gap,front.v.end());
  out.resize(N+1);
  if(mode==2){for(int j=phase;j<=L;j+=stride)verify(j);return;}
  lookup.resize(tail.limit+1);stamp.resize(tail.limit+1);
  nodes.push_back({-1,-1,-1,-1,0,N,{0,0,0}});
  prefix();
  if(acceptable(L))verify(L);
  if(mode==5 || (mode==6 && naive<16LL*(1+N))){
   if(ready){inflateEnd(&header);header=z_stream{};ready=false;}
   high=0;closed=false;
   for(const auto&v:Q)header_test(v.pos);
   return;
  }
  if(mode==1){for(const auto&v:Q)verify(v.pos);return;}
  if(!Q.empty()){
   ref.resize(N,0);link();
   Front f;f.init(ref);walk(0,f,0);need(scored==(long long)Q.size(),"count");
  }
 }
};
int main(int argc,char**argv){
 try{
  need(argc>=6,"bridge raw.deflate original_size crc32_hex extra_length 0=project|1=index_inflate|2=exhaustive|3=audit|4=snapshot|5=index_checkpoint|6=auto [stride phase]");
  Engine a;auto start=chrono::steady_clock::now();
  a.run(argv[1],stoi(argv[2]),(U)stoul(argv[3],nullptr,16),stoi(argv[4]),stoi(argv[5]),argc>=7?stoi(argv[6]):1,argc>=8?stoi(argv[7]):0);
  auto&g=a.good;sort(g.begin(),g.end());g.erase(unique(g.begin(),g.end()),g.end());
  cout<<"{\"input\":"<<a.M<<",\"direct\":"<<a.calls<<",\"headers\":"<<a.header_calls<<",\"queries\":"<<a.Q.size()<<",\"roots\":"<<a.roots<<",\"new_edges\":"<<a.live<<",\"propagated\":"<<a.scored<<",\"suffix_sum\":"<<a.naive<<",\"visited\":"<<a.emitted<<",\"forks\":"<<a.forks<<",\"undo\":"<<a.rolled<<",\"shadow_depth\":"<<a.height<<",\"bridge_bytes\":"<<a.bridges<<",\"checked\":"<<a.checked<<",\"ms\":"<<chrono::duration<double,milli>(chrono::steady_clock::now()-start).count()-a.readms<<",\"hits\":[";
  for(size_t i=0;i<g.size();i++)cout<<(i?",":"")<<g[i];
  cout<<"]}\n";return 0;
 }catch(exception&e){cerr<<"inconclusive: "<<e.what()<<"\n";return 2;}
}