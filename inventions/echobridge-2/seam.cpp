// EchoBridge 2: within a SINGLE active Huffman table (fixed or dynamic).
// G is total foreign span. x and G-x are multiples of stride. Offset convention
// [0,a),[a+x,b+x),[b+G,M). May also find a second cut inside the end token.
// Build on the exact same byte tables and independent zlib oracle as the pivot solver.
#define DUO_LIBRARY
#include "duo.cpp"
struct Move {int r=-1,gain=0,history=0;}; // transition to next grid edge
struct Bag {
 int offset=0;
 map<int,vector<int>> ids;
 // Labels have equal next token position, but may have different output
 // lengths and dictionaries. Preserve all left cuts, never alias histories.
 void insert(int k,int a){ids[k-offset].push_back(a);}
 void trim(int start,int stop){
  while(!ids.empty() && ids.begin()->first+offset<start)ids.erase(ids.begin());
  while(!ids.empty() && ids.rbegin()->first+offset>stop)ids.erase(prev(ids.end()));
 }
 void absorb(Bag &v){
  if(ids.size()<v.ids.size()){ids.swap(v.ids);swap(offset,v.offset);}
  for(auto&[k,list]:v.ids){
   auto& dst=ids[k+v.offset-offset];
   if(dst.size()<list.size())dst.swap(list);
   dst.insert(dst.end(),list.begin(),list.end());
  }
 }
};
struct Seam:Double{
 struct Seed{int a,r,k;};
 long long moves=0,opcount=0,cacheHit=0,merged=0,offers=0,windows=0;
 int method=0;
 long long valid_positions=0,duplicates=0;
 // In mode 3, certify exact equivalence by adjacent BYTE comparisons, not
 // by CRC equality. Each shifted column and row is monotone. The repaired
 // stream equals A[t+x] XOR (t<a? A[t]^A[t+x] :0)
 // XOR (t>=b? A[t+G]^A[t+x] :0); both indicator effects are independent.
 vector<int> leftRun,rightRun;
 map<pair<int,int>,bool> memo_pair;
 int lastX=-1;
 void classify(int x){
  lastX=x;memo_pair.clear();leftRun.assign((L-phase)/stride+1,0);rightRun=leftRun;
  for(int i=1;i<(int)leftRun.size();i++){
   int j=phase+(i-1)*stride;
   leftRun[i]=memcmp(front.v.data()+j,front.v.data()+j+x,stride)?i:leftRun[i-1];
   rightRun[i]=memcmp(front.v.data()+j+x,front.v.data()+j+G,stride)?i:rightRun[i-1];
  }
 }
 void confirm(int a,int x,int b){
  if(method!=3){Double::check(a,x,b);return;}
  if(lastX!=x)classify(x);
  auto key=make_pair(leftRun[(a-phase)/stride],rightRun[(b-phase)/stride]);
  auto it=memo_pair.find(key);
  if(it!=memo_pair.end()){
   duplicates++;valid_positions+=it->second;return;
  }
  need(memo_pair.size()<1200000,"pair budget");
  auto m=hits.size();Double::check(a,x,b);
  memo_pair[key]=(hits.size()!=m);valid_positions+=(hits.size()!=m);
 }
 unordered_map<int,Move> memo;
 // A fixed grid boundary is straddled by at most one instruction:
 // 15+5+15+13=48 bits. The stride is at least 64 bytes; the step end
 // is uniquely determined by its start and the current grid cell.
 Move advance(int p,int stop){
  need(++moves<15000000,"transition budget");
  if(method!=2){auto it=memo.find(p);if(it!=memo.end()){cacheHit++;return it->second;}}
  Move w;int start=p;
  while(p<stop){
   need(++opcount<500000000LL,"decode budget");
   int q=p;Cmd c=active.decode(front,q);
   if(q>stop){w.r=stop-p;break;}
   if(c.sym<0||c.sym==256||q<=p)break;
   w.history=max(w.history,c.dist-w.gain);w.gain+=c.len;p=q;
   if(w.gain>N)break;
  }
  if(p==stop)w.r=0;
  if(method!=2){
   need(memo.size()<2200000,"cell budget");memo.emplace(start,w);
  }
  return w;
 }
 Cmd bridge(int at,int skip,int&u){
  B save[12];memcpy(save,front.v.data()+at,12);
  memcpy(front.v.data()+at,front.v.data()+at+skip,12);
  auto cmd=active.decode(front,u);memcpy(front.v.data()+at,save,12);
  return cmd;
 }
 // Given the distance r from physical seam y back to its crossing token,
 // return exactly the output length required BEFORE this token.
 int request(int y,int x,int r){
  need(++offers<15000000,"query budget");
  int p=y*8-r;Cmd mid={0,0,0};
  if(r)mid=bridge(y,G-x,p);
  p-=8*x;
  if(mid.sym<0||p<0||p>tail.limit)return -1;
  if(mid.sym==256){
   int i=active.last?(p>tail.limit-8?0:-1):suffix_block(p);
   return i<0?-1:nodes[i].k;
  }
  int k=remain(p)-mid.len;
  return k<mid.dist?-1:k;
 }
 // Parse first bridge, then only the *remainder* of that cell.
 bool launch(const Seed&s,int x,int&k,Move&tr){
  int p=s.a*8-s.r;
  k=s.k;
  if(s.r){
   auto t=bridge(s.a,x,p);
   if(t.sym<0||t.sym==256||t.dist>k)return false;
   k+=t.len;
  }
  tr=advance(p+8*x,8*(s.a+x+stride));
  return tr.r>=0&&k>=tr.history&&k+tr.gain<=N;
 }
 void row(const vector<Seed>&starts,int x){
  // Each row is for one x. Memoized steps are shared across x.
  // Unmerged control uses exactly the same memo but enumerates each start independently.
  if(method==1){
   for(const auto&s:starts){
    int k;Move tr;
    if(!launch(s,x,k,tr))continue;
    for(int b=s.a+stride;b<=L;b+=stride){
     k+=tr.gain;int y=b+x;
     if(request(y,x,tr.r)==k)confirm(s.a,x,b);
     if(b+stride>L)break;
     tr=advance(y*8-tr.r,(y+stride)*8);
     if(tr.r<0||k<tr.history||k+tr.gain>N)break;
    }
   }
   return;
  }
  map<int,Bag> live;
  size_t next=0;
  for(int b=starts.front().a;b<=L;b+=stride){
   int y=b+x;
   map<int,Bag> future;
   for(auto&[r,v]:live){
    int K=request(y,x,r);
    if(K>=0){
     auto z=v.ids.find(K-v.offset);
     if(z!=v.ids.end())for(int a:z->second)confirm(a,x,b);
    }
    if(b+stride>L)continue;
    Move t=advance(y*8-r,(y+stride)*8);
    if(t.r<0)continue;
    v.trim(t.history,N-t.gain);if(v.ids.empty())continue;
    v.offset+=t.gain;
    if(!future[t.r].ids.empty())merged++;
    future[t.r].absorb(v);
   }
   if(next<starts.size() && starts[next].a==b){
    const Seed&s=starts[next++];int k;Move tr;
    if(b+stride<=L&&launch(s,x,k,tr)){
     if(!future[tr.r].ids.empty())merged++;
     future[tr.r].insert(k+tr.gain,b);
    }
   }
   live.swap(future);
   if(live.empty()&&next==starts.size())break;
  }
 }
 void seek(){
  int p=0,k=0;
  while(p<L*8&&k<=N){
   try{active.header(front,p);}catch(const runtime_error&){return;}
   need(++label<50000,"header limit");memo.clear();
   int a=(p+7)/8;a+=((phase-a)%stride+stride)%stride;
   vector<Seed> starts;bool more=false;
   while(p<=8*L&&k<=N){
    int q=p;Cmd c=active.decode(front,q);
    if(active.type&&a+stride<=L&&p<=8*a&&8*a<q){starts.push_back({a,8*a-p,k});a+=stride;}
    if(c.sym<0||c.dist>k||q>8*L)break;
    p=q;if(c.sym==256){more=!active.last;break;}
    k+=c.len;
   }
   if(!starts.empty()){
    windows++;for(int x=stride;x<G;x+=stride)row(starts,x);
   }
   if(!more)return;
  }
 }
 void run2(char**v,int m){
  auto f=ifstream(v[1],ios::binary|ios::ate);
  need(f.good()&&f.tellg()>=0&&f.tellg()<=24000000,"file");
  M=int(f.tellg());N=stoi(v[2]);want=stoul(v[3],nullptr,16);G=stoi(v[4]);
  stride=stoi(v[5]);phase=stoi(v[6]);method=m;
  need(N>=0&&N<=5000000 && stride>=64&&stride<=32768 && phase>=0&&phase<stride &&
      G>=2*stride && G%stride==0 && G<M && M-G<=2000000&&m>=0&&m<=3,"limits");
  L=M-G;
  long long c=L<phase?0:(L-phase)/stride+1;pairs=c*(c-1)/2*(G/stride-1);
  need(c*(G/stride-1)<3000000,"split grid budget");
  front.v.resize(M+24);front.limit=M*8;f.seekg(0);f.read((char*)front.v.data(),M);need(f.good(),"read");
  tail.limit=L*8;tail.v.assign(front.v.begin()+G,front.v.end());out.resize(N+1);
  lookup.resize(tail.limit+1);stamp.resize(tail.limit+1);
  nodes.push_back({-1,-1,-1,-1,0,N,{0,0,0}});
  seek();sort(hits.begin(),hits.end());
 }
};
int main(int argc,char**argv){
 try{
  need(argc>=7,"seam raw N crcHex G step phase [0=merge|1=no_merge|2=no_cell_cache|3=equivalent_representatives]");
  auto t=chrono::steady_clock::now();Seam e;e.run2(argv,argc>=8?stoi(argv[7]):0);
  cout<<"{\"scope\":\"same_huffman_payload\",\"grid\":"<<e.pairs<<",\"blocks\":"<<e.windows<<",\"queries\":"<<e.offers<<",\"transitions\":"<<e.moves<<",\"merged\":"<<e.merged<<",\"memo\":"<<e.cacheHit<<",\"opcount\":"<<e.opcount<<",\"zlib\":"<<e.tests<<",\"placements\":"<<(e.method==3?e.valid_positions:(long long)e.hits.size())<<",\"same_bytes_skipped\":"<<e.duplicates<<",\"ms\":"<<chrono::duration<double,milli>(chrono::steady_clock::now()-t).count()<<",\"hits\":[";
  for(size_t i=0;i<e.hits.size();i++){auto v=e.hits[i];cout<<(i?",":"")<<"["<<v[0]<<","<<v[1]<<","<<v[2]<<"]";}
  cout<<"]}\n";
 }catch(const exception&e){cerr<<"inconclusive: "<<e.what()<<"\n";return 2;}
}