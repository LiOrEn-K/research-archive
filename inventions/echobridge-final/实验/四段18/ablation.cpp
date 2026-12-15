// EB14: stock gzip decision plus optional certified rejection at a bit-level join.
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
struct Left{
 int a,b,c; // first prefix length, gap1, physical start of gap2
 int residual; // number of pre-seam bits of an unfinished command
 uint64_t word;
 I emitted;
};
struct Batch{
 Block h{};bool fin=false;
 vector<Left> left;
};
struct Sets{
 int*matrix=nullptr;
 void witness(int c,int skip,int length){
  need(matrix&&c>0&&c<=15*G&&skip>0&&skip<=64*G&&length>=G&&length<=15*G,"matrix");
  int &q=matrix[(c/G)*65+skip/G];
  int bit=1<<(length/G);
  need((q&bit)==0,"repeated prefix");q|=bit;
 }
 int through=0;bool capturing=false;
 vector<unique_ptr<Batch>> batches;
 unordered_map<string,int> id;
 int first=0,bias=0;
 void add(const Block&h,bool last,int cut,int start,I count,const B*data){
  string key;key+=char(last);key+=char(h.L.size()-256);
  for(auto v:h.L)key+=char(v);
  for(auto v:h.D)key+=char(v);
  if(!id.count(key)){
   need(id.size()<1024,"table budget");
   id[key]=int(batches.size());
   auto q=make_unique<Batch>();q->h=h;q->fin=last;batches.push_back(move(q));
  }
  int r=cut*8-start;uint64_t w=0;
  need(r>=0&&r<48&&cut>first,"cut range");
  if(r){memcpy(&w,data+cut-8,8);w&=(~uint64_t(0)<<(64-r));}
  batches[id[key]]->left.push_back({first,bias,cut+bias,r,w,count});
 }
};
struct Filter{
 Sets*sets=nullptr;
 const B*rear=nullptr;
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
  z.next_in=rear?(B*)rear+y:b.v.data()+y;z.avail_in=stop-y;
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
 // Memoized necessary condition for a complete post-seam command boundary.
 T ask(Block&h,bool final,int pos,int bound){
  I emitted=0;T t{-bound,0};trace.clear();
  int next=((pos+step-1)/step)*step;
  while(pos<bound*8){
   if(pos>=next){
    int slot=pos/step;next=(slot+1)*step;
    auto &hit=memo[slot];m[PROBES]++;
    if(hit.bit==pos && (hit.t.end>=0||-hit.t.end>=bound)){m[HITS]++;t=hit.t;break;}
    trace.push_back({pos,emitted});
   }
   auto cmd=h.read(b,pos);m[TOKENS]++;
   if(pos>bound*8)break;
   if(cmd.sym<0){t={0,0};break;}
   if(cmd.sym==256){t=rest(pos,bound,final);break;}
   emitted+=cmd.len;
  }
  if(t.end>0)t.needN-=emitted;
  for(const auto&x:trace)memo[x.bit/step]={x.bit,{t.end,t.end>0?t.needN+x.emitted:0}};
  return t;
 }
 void dispatch(int cut,Block*ph=nullptr,bool last=false,int start=0,I total=0){
  if(sets&&(cut<=max(sets->through,sets->first)||(sets->capturing&&!ph)))return;
  if(sets&&!sets->capturing&&cut+G<n)sets->witness(sets->first,sets->bias,cut-sets->first);
  m[CUTS]++;
  int hi=min(n-1,cut+gap);hi-=hi%G;
  if(ph&&sets&&hi>cut){
   m[TRIED]+=(hi-cut)/G;m[CUSTOM]+=(hi-cut)/G;
   sets->add(*ph,last,cut,start,total,b.v.data());return;
  }
  for(int y=hi;y>cut;y-=G){
   m[TRIED]++;
   m[FALL]++;replay(cut,y);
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
    bool fin=b.get(pos,1);Block h{};h.type=b.get(pos,2);
    if(h.type==0){
     pos=(pos+7)&~7;
     if(pos+32>b.limit)break;
     int len=b.get(pos,16);
     if((len^65535)!=b.get(pos,16))break;
     pos+=len*8;total+=len;
     while(c<=reach&&c*8<=pos){dispatch(c);c+=G;}
    }else if(h.type<=2){
     try{h.table(b,pos);}catch(const runtime_error&){break;}
     if(!sets)fill(memo.begin(),memo.end(),Cached{});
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
enum{FIRST=NS,GROUPS,STATES,MICRO,DISTINCT,PAIRS_SEEN,EDGE_TOKENS,VECTOR_CALLS,ROWS_EMITTED,WINDOW_TEST,EXACT,RECHECK,DONE,MSK,LOADS,FALI,ACTIVE,TESTEOB,SKIPPAGES,SKIPPAIRS,INDEXNS,SOLVENS,CONVENTIONAL,HOPHIT,HOPMISS,HOPTOK,SHORT,HOPS,PRENS,PAUSED,RESUMED,BLOCKED,SPLITOK,REQUESTS,PEAKQUEUE,QUEUESLOTS,UNIQUE,PEAKKEYS,NCOUNT};
struct Bounds {
 // An EOB at physical bit e with trailer N must leave at least one possible
 // entry count L. If r bits of a token lie before aligned right page y,
 // K = e - 8y + r is the bit length of a whole number of commands.
 int low=1,ld=1,high=1,hd=1;
 bool on=false;
 int eob=0,len=0;
 struct PointE {int bit;I out;};
 vector<PointE> hits;
 void add(int lo,int hi,int n){
  if(!n)return;
  if(lo*ld<low*n){low=lo;ld=n;}
  if(hi*hd>high*n){high=hi;hd=n;}
 }
 void init(const Block&h,const B*d,int n,I minout,bool tight){
  len=h.L[256];
  for(int i=0;i<=h.hx.mask;i++)if((h.hx.m[i]>>4)==257){eob=i;break;}
  if(!tight){low=0;high=129;}else{
   for(int i=0;i<256;i++)if(h.L[i])add(1,1,h.L[i]);
   for(int j=257;j<int(h.L.size())&&j<=285;j++)if(h.L[j]){
    int i=j-257;
    for(int a=0;a<int(h.D.size())&&a<30;a++)if(h.D[a]){
     int nc=h.L[j]+le[i]+h.D[a]+(a<4?0:a/2-1);
     add(lb[i],lb[i]+(1<<le[i])-1,nc);
    }
   }
  }
  U mask=(1u<<len)-1;
  for(int j=0;j+8<n;j++){
   U v=u32(d+j);
   for(int a=0;a<8;a++,v>>=1){
    if((v&mask)!=unsigned(eob))continue;
    int pos=j+(a+len+7)/8;
    if(pos+8>n)continue;
    I z=u32(d+pos+4);
    if(z<minout||z>LIM)continue;
    hits.push_back({j*8+a,z});
    if(hits.size()>4096){hits.clear();return;} // high-density window: conservative replay
   }
  }
  on=true;
 }
 bool possible(int y,int bound,I least,I most,int rmax,const B*d)const{
  if(!on)return true;
  U w=u32(d+y);
  for(int p=1;p<len;p++){
   if((w&((1u<<p)-1))!=unsigned(eob>>(len-p)))continue;
   int j=y+(p+7)/8;if(j+8>bound)continue;
   I out=u32(d+j+4);
   if(out>=least&&out<=most)return true;
  }
  auto it=lower_bound(hits.begin(),hits.end(),y*8,[](const PointE&p,int bit){return p.bit<bit;});
  for(;it!=hits.end();++it){
   if((it->bit+len+7)/8+8>bound)break;
   I k=it->bit-8*y;
   if((it->out-least)*ld>=k*low&&(it->out-most)*hd<=(k+rmax)*high)return true;
  }
  return false;
 }
};
struct Solver {
 const B*d;int n,step,gap,span,mode;I*stats;
 vector<array<int,5>>answers;
 Bits stub;
 Filter&f;
 Solver(const B*data,int size,Filter&pool,int opt,I*stats_):d(data),n(size),step(pool.step),gap(pool.gap),span(pool.span),mode(opt),stats(stats_),f(pool){
  stub.v.resize(32);stub.limit=192;
 }
 void check(const Left&l,int y){
  stats[RECHECK]++;
  const B*heads[]={d,d+l.a+l.b,d+y};
  int chunks[]={l.a,l.c-l.a-l.b,min(n-y,span)};
  Guard real;real.init();auto&z=real.z;
  B out[65536];
  for(int i=0;i<3;i++){
   z.next_in=(B*)heads[i];z.avail_in=chunks[i];
   do{
    z.next_out=out;z.avail_out=sizeof out;
    int r=inflate(&z,Z_NO_FLUSH);
    if(z.total_out>LIM)return;
    if(r==Z_STREAM_END){
     if(i==2&&int(z.avail_in)<chunks[i]){
      answers.push_back({l.a,l.b,chunks[1],y-l.c,chunks[2]-int(z.avail_in)});
      stats[DONE]++;
     }
     return;
    }
    if(r!=Z_OK)return;
   }while(z.avail_in||i==2);
  }
 }
 void solve(Batch&q){
  stats[GROUPS]++;stats[STATES]+=q.left.size();
  fill(f.memo.begin(),f.memo.end(),Cached{});
  auto&h=q.h;bool last=q.fin;
  // Sorted by entering output count. A second physical cut permits a window of following pages.
  vector<const Left*> all;
  for(auto&l:q.left)all.push_back(&l);
  sort(all.begin(),all.end(),[](auto a,auto b){return a->emitted<b->emitted;});
  vector<vector<const Left*>> grouped;
  if(mode==1||mode==3||mode==5){
   unordered_map<string,size_t>id;
   for(auto a:all){
    string key((const char*)&a->word,8);key+=char(a->residual);
    if(!id.count(key)){id[key]=grouped.size();grouped.emplace_back();}
    grouped[id[key]].push_back(a);
   }
  }
  vector<int>active(2+n/G,0);
  for(auto a:all){active[a->c/G+1]++;active[min(a->c+gap,n-1)/G+1]--;}
  int running=0;
  int rmax=0;for(auto l:all)rmax=max(rmax,l->residual);
  Bounds limits;
  auto ti=chrono::steady_clock::now();
  if(last&&mode>=3)limits.init(h,f.b.v.data(),n,all.front()->emitted,mode!=5);
  stats[INDEXNS]+=chrono::duration_cast<chrono::nanoseconds>(chrono::steady_clock::now()-ti).count();
  int elen=h.L[256],ecode=-1;
  for(int i=0;i<=h.hx.mask;i++)if((h.hx.m[i]>>4)==257){ecode=i;break;}
  vector<vector<int>> activeCuts(grouped.size());
  for(size_t j=0;j<grouped.size();j++){
   for(auto l:grouped[j])activeCuts[j].push_back(l->c);
   sort(activeCuts[j].begin(),activeCuts[j].end());
  }
  int width=0;
  for(int i=257;i<int(h.L.size())&&i<=285;i++)if(h.L[i])width=max(width,h.L[i]+le[i-257]);
  int dw=0;
  for(int i=0;i<int(h.D.size())&&i<=29;i++)if(h.D[i])dw=max(dw,h.D[i]+(i<4?0:i/2-1));
  int maxphase=max(width+dw,h.hx.width)-1;
  need(maxphase<=47,"phase bound");
  for(int y=G;y<n;y+=G){
   running+=active[y/G];if(!running)continue;
   stats[DISTINCT]++;stats[LOADS]+=running;
   int bound=min(n,y+span);
   if(limits.on){
    stats[TESTEOB]++;
    if(!limits.possible(y,bound,all.front()->emitted,all.back()->emitted,rmax,f.b.v.data())){
     stats[SKIPPAGES]++;stats[SKIPPAIRS]+=running;continue;
    }
   }
   T state[64];bool ready[64]={};
   memcpy(stub.v.data()+8,f.b.v.data()+y,12);
   auto lookup=[&](int delta,bool end)->T{
    if(y*8+delta>bound*8)return {0,0};
    int index=delta+(end?48:0);
    need(index>=0&&index<64,"micro");
    if(!ready[index]){
     stats[MICRO]++;
     state[index]=end?f.rest(y*8+delta,bound,last):f.ask(h,last,y*8+delta,bound);
     ready[index]=true;
    }
    return state[index];
   };
   auto activeHere=[&](const Left&l){return l.c<y&&y<=l.c+gap;};
   struct Crossing{int phase,len;bool end;};
   auto decode=[&](const Left&l)->Crossing{
    if(l.residual==0)return{0,0,false};
    int pos=64-l.residual;memcpy(stub.v.data(),&l.word,8);
    auto cmd=h.read(stub,pos);stats[EDGE_TOKENS]++;
    if(cmd.sym<0||pos>64+8*(bound-y))return {-1,0,false};
    need(pos>64&&pos-64<=47,"phase landing");
    return {pos-64,cmd.sym==256?0:cmd.len,cmd.sym==256};
   };
   auto quota=[&](Crossing cmd)->I{
    if(cmd.phase<0)return -1;
    auto t=lookup(cmd.phase,cmd.end);
    if(t.end<=0||t.end>bound)return -1;
    return t.needN-cmd.len;
   };
   auto match=[&](const vector<const Left*>&v,I low,I high,auto visit){
    stats[VECTOR_CALLS]++;
    if(high<0||high<v.front()->emitted||low>v.back()->emitted)return;
    auto p=lower_bound(v.begin(),v.end(),low,[](const Left*l,I m){return l->emitted<m;});
    for(;p!=v.end()&&(*p)->emitted<=high;++p){
     stats[ROWS_EMITTED]++;
     if(activeHere(**p))visit(**p);
    }
   };
   if(mode==0){
    for(auto a:all)if(activeHere(*a)){
     stats[PAIRS_SEEN]++;
     if(quota(decode(*a))==a->emitted){stats[EXACT]++;check(*a,y);}
    }
   }else if(mode==1||mode==3||mode==5){
    for(size_t g=0;g<grouped.size();g++){
     auto &cs=activeCuts[g];auto p=lower_bound(cs.begin(),cs.end(),y-gap);
     if(p==cs.end()||*p>=y)continue;
     auto &v=grouped[g];stats[ACTIVE]++;
     stats[PAIRS_SEEN]++;
     I needed=quota(decode(*v[0]));
     if(needed>=0)match(v,needed,needed,[&](const Left&l){stats[EXACT]++;check(l,y);});
    }
   }else{
    auto back=[&](int t,bool e){
     T z=lookup(t,e);
     if(z.end<=0||z.end>bound)return;
     bool interval=t!=0&&!e;
     I low=z.needN-(interval?258:0),high=z.needN-(interval?1:0);
     match(all,low,high,[&](const Left&l){
      if((t==0)!=(l.residual==0))return;
      stats[WINDOW_TEST]++;stats[PAIRS_SEEN]++;
      auto cmd=decode(l);
      if(cmd.phase!=t||cmd.end!=e||l.emitted+cmd.len!=z.needN)return;
      stats[EXACT]++;check(l,y);
     });
    };
    for(int t=0;t<=maxphase;t++)back(t,false);
    // EOB split across a page. Only offsets completing the actual canonical EOB are possible.
    int len=elen,code=ecode;
    need(code>=0,"no EOB");
    U w=u32(stub.v.data()+8);
    for(int t=1;t<len;t++)if((w&((1u<<t)-1))==unsigned(code>>(len-t)))back(t,true);
   }
  }
 }
};
extern "C" __declspec(dllexport)
int bound18(const B*d,int n,int left,int gap1,int mid,int gap2,int span,int way,int step,I*stats,int*out,int room,int*matrix){
 if(!matrix||way<0||left>15*G||gap1>64*G||mid>=left||mid%G)return -1;
 fill(matrix,matrix+16*65,0);
 if(!d||!stats||!out||n<20||n>134217728||left<G||left>1048576||left%G||gap1<G||gap1>16777216||
  gap2<G||gap2>16777216||mid<G||mid>1048576||span<8||span>33554432||way<0||way>14||step<32||step>8192||room<1)return -1;
 try{
  Sets sets;sets.matrix=matrix;I a[NS]={};fill(stats,stats+NCOUNT,0);
  Guard base;base.init();auto &z=base.z;B tmp[65536];
  Filter global(d,n,left,gap2,span,3,step,stats);
  auto pstart=chrono::steady_clock::now();
  Solver work(d,n,global,(way==3)?3:1,stats);
  // A preliminary pass records the exact uncompleted command at each possible first cut.
  Sets roots;
  struct Start{int index=-1;Left l{};};
  vector<Start>at(left/G+1);
  if(way){
   Filter initial(d,n,left,gap1,span,1,step,a);
   roots.capturing=true;initial.sets=&roots;initial.all();
   for(size_t i=0;i<roots.batches.size();i++)
    for(auto l:roots.batches[i]->left)at[l.c/G]={int(i),l};
  }
  struct Hop{int pos,extra,minimum,status;};
  // A hop is never keyed solely by a byte location. The source table, its final flag,
  // the incoming complete-token bit offset, and destination page end are fixed.
  unordered_map<uint64_t,Hop> bank;
  unordered_map<uint64_t,Hop> shortBank;
  Bits cross;cross.v.resize(32);cross.limit=192;
  const bool reverseOrder=(way==12||way==13);
  int reach=0;
  for(int c=G;c<=left&&c+G<n;c+=G){
   z.next_in=(B*)d+c-G;z.avail_in=G;bool stop=false;
   do{
    z.next_out=tmp;z.avail_out=sizeof(tmp);
    if(inflate(&z,Z_NO_FLUSH)!=Z_OK||z.total_out>LIM){stop=true;break;}
   }while(z.avail_in);
   if(stop)break;
   reach=c;
  }
  auto fallback=[&](int c,int off,int skip){
   int start=c+off;sets.bias=off;sets.first=c;
   int size=min(n-start,left+G-c+64);
   Bytes patch;patch.reserve(size+c);patch.insert(patch.end(),d,d+c);patch.insert(patch.end(),d+start,d+start+size);
   Filter f(patch.data(),int(patch.size()),left+G,gap2,span,1,step,a);
   sets.through=skip;f.rear=d+off;f.n=n-off;f.sets=&sets;f.all();
   stats[CONVENTIONAL]++;
   for(int j=0;j<NS-1;j++)stats[j]+=a[j];
   for(auto v:f.valid)work.answers.push_back({c,off,v[0]-c,v[1]-v[0],v[2]});
  };
  // Physical pages form a DAG. Each request for a given page arrives before it is drained.
  struct Job{int c,off,index,pos; I total;};
  vector<vector<Job>> buckets;
  if(way==14)buckets.resize((min(n,left+gap1+mid))/G+2);
  I queued=0;
  auto enqueue=[&](int edge,int c,int off,int index,int pos,I total){
   if(edge>off+left+G||edge+G>=n)return;
   need(edge/G<int(buckets.size()),"bucket");buckets[edge/G].push_back({c,off,index,pos,total});
   queued++;stats[PEAKQUEUE]=max(stats[PEAKQUEUE],queued);
  };
  for(int ii=G;ii<=reach;ii+=G){
   int c=reverseOrder?reach+G-ii:ii; if(c<=left-mid)continue;
   for(int jj=G;jj<=gap1;jj+=G){
    int off=reverseOrder?jj:(gap1/G+1)*G-jj;
    int start=c+off;if(start+2*G>=n)continue;
    sets.bias=off;sets.first=c;stats[FIRST]++;
    int skip=c;
    auto conventional=[&](){fallback(c,off,skip);};
    auto root=at[c/G];
    if(root.index<0){conventional();continue;}
    auto &ref=*roots.batches[root.index];auto &h=ref.h;
    I total=root.l.emitted;
    int pos=start*8;
    if(root.l.residual){
     int p=64-root.l.residual;
     memcpy(cross.v.data(),&root.l.word,8);memcpy(cross.v.data()+8,d+start,12);
     auto cmd=h.read(cross,p);
     if(cmd.sym<0||cmd.dist>total)continue;
     if(cmd.sym==256){if(!ref.fin)conventional();continue;}
     if(p<=64||p>111){conventional();continue;}
     pos+=p-64;total+=cmd.len;
    }
    if(way==14){enqueue(start+G,c,off,root.index,pos,total);continue;}
    for(int edge=start+G;edge<=off+left+G&&edge+G<n;edge+=G){
     stats[REQUESTS]++;
     int phase=pos-(edge-G)*8;need(-48<phase&&phase<48,"two-sided phase");
     bool cache=way>=2&&((way!=5&&way!=6)||total>=32768);
     auto key=(uint64_t(root.index)<<32)|uint32_t(pos);
     bool useShort=way==9&&total<32768;
     auto&dictionary=useShort?shortBank:bank;
     if(useShort)key=(key<<15)|uint64_t(total);
     auto found=dictionary.find(key);Hop hop{};
     bool waiting=found!=dictionary.end()&&found->second.status==2;
     bool revisit=waiting&&total>=found->second.minimum;
     if(waiting&&!revisit)stats[BLOCKED]++;
     if(cache&&found!=dictionary.end()&&(way!=8||total>=found->second.minimum)&&!revisit){
      hop=found->second;stats[HOPHIT]++;
     }else{
      int add=0,req=0,status=0,bit=pos;
      bool remember=true;
      if(way>=10){
       if(revisit){
        stats[RESUMED]++;
        if(way==11||way==13){
         const auto &old=found->second;bit=old.pos;add=old.extra;req=old.minimum;
        }
       }
       // Only advance the symbolic parser. No back-reference data are instantiated.
       // The suspended step is included; it will be legal for any larger history
       // that reaches the accumulated requirement. Park after its last bit.
       while(bit<edge*8){
        int next=bit;auto cmd=h.read(global.b,next);stats[HOPTOK]++;
        if(next>edge*8)break;
        if(cmd.sym<0){status=-1;break;}
        bit=next;
        if(cmd.sym==256){status=1;break;}
        req=max(req,cmd.dist-add);add+=cmd.len;
        if(total<req){status=2;stats[PAUSED]++;break;}
       }
       if(revisit&&!status)stats[SPLITOK]++;
      }else if(way<=5){
      while(bit<edge*8){
       int next=bit;auto cmd=h.read(global.b,next);stats[HOPTOK]++;
       if(next>edge*8)break;
       if(cmd.sym<0){status=-1;break;}
       bit=next;
       if(cmd.sym==256){status=1;break;}
       req=max(req,cmd.dist-add);add+=cmd.len;
      }
      }else if(total>=32768||way==7){
      while(bit<edge*8){
       int next=bit;auto cmd=h.read(global.b,next);stats[HOPTOK]++;
       if(next>edge*8)break;
       if(cmd.sym<0){status=-1;break;}
       bit=next;
       if(cmd.sym==256){status=1;break;}
       add+=cmd.len;
      }
       if(way==8)req=32768;
      }else{
      while(bit<edge*8){
       int next=bit;auto cmd=h.read(global.b,next);stats[HOPTOK]++;
       if(next>edge*8)break;
       if(cmd.sym<0){status=-1;break;}
       bit=next;
       if(cmd.sym==256){status=1;break;}
       if(cmd.dist>total+add){remember=false;status=-1;stats[SHORT]++;break;}
       add+=cmd.len;
      }
       if(way==8)req=int(total);
      }
      hop={bit,add,req,status};stats[HOPMISS]++;
      if(cache&&remember)dictionary[key]=hop;
     }
     if(total<hop.minimum){
      stats[SHORT]++;
      if(way!=4)break;
     }
     if(hop.status<0)break;
     if(hop.status>0){
      if(!ref.fin||(hop.pos+7)/8+8>edge)conventional();
      break;
     }
     total+=hop.extra;pos=hop.pos;
     if(total>LIM)break;
     int choices=min(n-1-edge,gap2)/G;
     stats[CUTS]++;stats[TRIED]+=choices;stats[CUSTOM]+=choices;
     sets.witness(c,off,edge-off-c);sets.add(h,ref.fin,edge-off,pos-8*off,total,d+off);
     skip=edge-off;
    }
   }
  }
  if(way==14){
   auto keyOf=[](const Job&j){return (uint64_t(j.index)<<32)|uint32_t(j.pos);};
   for(size_t i=1;i<buckets.size();++i){
    auto&v=buckets[i];int edge=int(i)*G;
    stats[REQUESTS]+=v.size();stats[QUEUESLOTS]+=v.capacity()*sizeof(Job);
    sort(v.begin(),v.end(),[&](const Job&x,const Job&y){
     if(keyOf(x)!=keyOf(y))return keyOf(x)<keyOf(y);
     return x.total>y.total;
    });
    I keys=0;
    for(size_t j=0;j<v.size();){
     size_t k=j+1;while(k<v.size()&&keyOf(v[k])==keyOf(v[j]))k++;
     ++keys;
     auto&ref=*roots.batches[v[j].index];const auto&h=ref.h;
     int bit=v[j].pos,req=0,add=0,status=0;
     // The largest available history is known before this page is inspected.
     while(bit<edge*8){
      int next=bit;auto cmd=h.read(global.b,next);stats[HOPTOK]++;
      if(next>edge*8)break;
      if(cmd.sym<0){status=-1;break;}
      bit=next;
      if(cmd.sym==256){status=1;break;}
      req=max(req,cmd.dist-add);add+=cmd.len;
      if(req>v[j].total){status=2;stats[PAUSED]++;break;}
     }
     for(size_t t=j;t<k;++t){
      const Job &a0=v[t];int c=a0.c,off=a0.off;
      queued--;
      need(a0.total<=v[j].total&&-48<a0.pos-(edge-G)*8&&a0.pos-(edge-G)*8<48,"sort order");
      if(req>a0.total){stats[SHORT]++;continue;}
      if(status<0)continue;
      if(status>0){
       need(status==1,"unexpected parked result");
       if(!ref.fin||(bit+7)/8+8>edge)fallback(c,off,edge-G-off);
       continue;
      }
      I total=a0.total+add;
      if(total>LIM)continue;
      int choices=min(n-1-edge,gap2)/G;
      stats[CUTS]++;stats[TRIED]+=choices;stats[CUSTOM]+=choices;
      sets.first=c;sets.bias=off;
      sets.witness(c,off,edge-off-c);sets.add(h,ref.fin,edge-off,bit-8*off,total,d+off);
      enqueue(edge+G,c,off,a0.index,bit,total);
     }
     j=k;
    }
    stats[UNIQUE]+=keys;stats[PEAKKEYS]=max(stats[PEAKKEYS],keys);
   }
   need(queued==0,"unprocessed pages");
  }
  stats[HOPS]=bank.size()+shortBank.size();
  stats[PRENS]=chrono::duration_cast<chrono::nanoseconds>(chrono::steady_clock::now()-pstart).count();
  auto start=chrono::steady_clock::now();
  for(auto &q:sets.batches)work.solve(*q);
  stats[SOLVENS]=chrono::duration_cast<chrono::nanoseconds>(chrono::steady_clock::now()-start).count();
  need(stats[LOADS]==stats[CUSTOM],"active pairs");
  sort(work.answers.begin(),work.answers.end());
  int k=int(work.answers.size());if(k>room)return -2;
  for(int i=0;i<k;i++)for(int j=0;j<5;j++)out[5*i+j]=work.answers[i][j];
  return k;
 }catch(...){return -3;}
}