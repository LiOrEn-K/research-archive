// Two non-contiguous inserted runs, sector granularity. Uses bridge.cpp unchanged.
// The first insertion has unknown size x. At a physical seam p the left label
// (p,x,k) commits to output k but NOT to dictionary bytes. The right side is
// tested in physical coordinates; only the difference G-x enters its bridge.
// A fixed stride is required. Large searches use a restricted pivot class.
#define main single_gap_entry
#include "bridge.cpp"
#undef main
#include <map>
#include <set>
#include <tuple>
using Key=tuple<int,int,int>;
struct Double:Engine{
 map<Key,vector<int>> groups;
 vector<array<int,3>> hits;
 long long pairs=0,probes=0,splits=0,inspected=0,middle=0,rights=0,matched=0,tests=0,skipped=0;
 int G=0;
 bool replay(int a,int x,int b,U&value){
  if(b<=a||b>L)return false;
  need(++tests<=1000000 && tests*(N+L+1LL)<10000000000LL,"verification budget");
  Bytes bytes;bytes.reserve(L);
  bytes.insert(bytes.end(),front.v.begin(),front.v.begin()+a);
  bytes.insert(bytes.end(),front.v.begin()+a+x,front.v.begin()+b+x);
  bytes.insert(bytes.end(),front.v.begin()+b+G,front.v.begin()+M);
  z_stream s{};need(inflateInit2(&s,-15)==Z_OK,"zlib");
  s.next_in=bytes.data();s.avail_in=L;s.next_out=out.data();s.avail_out=N+1;
  int rc=inflate(&s,Z_FINISH);bool ok=rc==Z_STREAM_END&&int(s.total_in)==L&&int(s.total_out)==N;if(ok)value=crc32(0,out.data(),N);
  inflateEnd(&s);return ok;
 }
 void check(int a,int x,int b){
  U crc;if(replay(a,x,b,crc)&&crc==want)hits.push_back({a,x,b});
 }
 long long rectangles=0,area=0,axis=0;
 // At the same physical stored block and (x,k), varying a changes only
 // pre-block symbols. Varying b changes only fixed-length stored literals.
 // Later commands, including overlapping copies, select a fixed source for
 // each output byte. Thus equal-length CRC is affine on this rectangle.
 void cross(const vector<int>&left,int x,int b,int stop){
  int rows=left.size(),cols=(stop-b+stride-1)/stride;
  if(rows<3||cols<3||control==3){
   for(int a:left)for(int j=b;j<stop;j+=stride)check(a,x,j);
   return;
  }
  map<U,vector<int>> hash;U corner=0;int first=-1;
  rectangles++;area+=1LL*rows*cols;
  for(int a:left){
   U crc;axis++;
   if(!replay(a,x,b,crc))continue;
   hash[crc].push_back(a);if(first<0){first=a;corner=crc;}
  }
  if(first<0)return;
  for(int j=b;j<stop;j+=stride){
   U v=corner;
   if(j!=b){axis++;if(!replay(first,x,j,v))continue;}
   auto it=hash.find(want^v^corner);
   if(it!=hash.end())for(int a:it->second)check(a,x,j);
  }
 }
 // For one physical block, sweep every (x,k) label together. No history bytes
 // are copied. Each suffix stores just the required output coordinate, or -1.
 // A candidate right seam y can query all left cuts at once by (x,K-h-mid).
 using Labels=map<int,map<int,vector<int>>>;
 map<int,Labels> agenda;
 long long sweep=0,decodes=0,passes=0;
 long long pref=0,post=0,joined=0;bool complete=false;
 // An equal-length stored suffix can defeat length-only joins. At the
 // last stored block, replace k by (k,shifted prefix checksum) and join
 // against constant-length literal suffixes. Includes any preceding copies.
 void stored_join(int start,int end,Labels&bucket){
  int R=end-start;
  if(R<=0||R>N)return;
  int k=N-R,y=start+((phase-start)%stride+stride)%stride;
  for(auto&[x,labels]:bucket){
   if(end-x!=L)continue;
   auto it=labels.find(k);if(it==labels.end())continue;
   map<U,vector<int>> table;
   for(int a:it->second){
    if(a+x>start)continue;
    need(++pref*(1LL+N+L)<6000000000LL,"prefix CRC budget");
    z_stream s{};need(inflateInit2(&s,-15)==Z_OK,"prefix start");
    s.next_out=out.data();s.avail_out=N+1;
    int code=Z_OK;
    if(a){s.next_in=front.v.data();s.avail_in=a;code=inflate(&s,Z_NO_FLUSH);}
    if(code==Z_OK&&!s.avail_in){
     s.next_in=front.v.data()+a+x;s.avail_in=start-a-x;code=inflate(&s,Z_NO_FLUSH);
    }
    bool ok=code==Z_OK&&!s.avail_in&&int(s.total_out)==k;
    inflateEnd(&s);
    if(ok)table[crc32_combine(crc32(0,out.data(),k),0,R)].push_back(a);
   }
   for(int j=y;j<end;j+=stride){
    need(++post*(1LL+R)<6000000000LL,"suffix CRC budget");
    U crc=crc32(0,front.v.data()+start,j-start);
    crc=crc32(crc,front.v.data()+j+G-x,end-j);
    auto i=table.find(want^crc);
    if(i!=table.end())for(int a:i->second){joined++;check(a,x,j-x);}
   }
  }
 }
 int remain(int p){
  int ret=-1;stack1.clear();
  while(p<=tail.limit){
   if(stamp[p]==label){ret=lookup[p];break;}
   need(++decodes<550000000LL&&stack1.size()<3000000,"suffix budget");
   int st=p;Cmd c=active.decode(tail,p);
   if(c.sym<0||p>tail.limit){stamp[st]=label;lookup[st]=-1;break;}
   if(c.sym==256){
    int v=active.last?(p>tail.limit-8?0:-1):suffix_block(p);
    ret=v<0?-1:nodes[v].k;stamp[st]=label;lookup[st]=ret;break;
   }
   stack1.push_back({st,c});
  }
  for(auto it=stack1.rbegin();it!=stack1.rend();++it){
   if(ret>=0){ret-=it->op.len;if(ret<it->op.dist)ret=-1;}
   stamp[it->p]=label;lookup[it->p]=ret;
  }
  return ret;
 }
 // When the second splice interrupts the very header that would be used
 // as a pivot, an unmodified header cannot validate the branch. Rebuild only
 // the bounded left bytes of that header in normalized tail coordinates.
 // The result for a given (physical header bit,x) is a map: (k,b).
 map<pair<int,int>,vector<pair<int,int>>> damaged_heads;
 unique_ptr<Table> candidate_table=make_unique<Table>();
 set<array<int,3>> same_test;
 long long htries=0,hops=0,htests=0;
 const vector<pair<int,int>>& patch_header(int p,int x){
  auto&outcomes=damaged_heads[{p,x}];
  auto &tbl=*candidate_table;
  int u=p-8*x;
  if(u<0||u>=tail.limit)return outcomes;
  int first=(u+7)/8;first+=((phase-first)%stride+stride)%stride;
  int anchor=u/8;
  for(int b=first;b*8<u+2304&&b<L;b+=stride){
   need(++htries<1100000,"header load");
   B save[292];int count=b-anchor;need(count>=0&&count<=289,"header size");
   memcpy(save,tail.v.data()+anchor,count);
   memcpy(tail.v.data()+anchor,front.v.data()+anchor+x,count);
   int q=u;bool good=true;
   try{tbl.header(tail,q);}catch(const runtime_error&){good=false;}
   memcpy(tail.v.data()+anchor,save,count);
   if(!good||q>tail.limit)continue;
   if(q<=b*8)break;
   int delta=0,minhistory=0;
   if(!tbl.type){delta=(tbl.end-q)/8;q=tbl.end;}
   else{
    bool ended=false;
    while(q<tail.limit){
     need(++hops<120000000LL,"header token cap");
     auto c=tbl.decode(tail,q);
     if(c.sym<0||q>tail.limit)break;
     if(c.sym==256){ended=true;break;}
     minhistory=max(minhistory,c.dist-delta);
     delta+=c.len;if(delta>N)break;
    }
    if(!ended)continue;
   }
   if(q>tail.limit)continue;
   int parent=tbl.last?(q>tail.limit-8?0:-1):suffix_block(q);
   if(parent<0)continue;
   int k=nodes[parent].k-delta;
   if(k>=minhistory)outcomes.emplace_back(k,b);
  }
  return outcomes;
 }
 const vector<pair<int,int>>& check_heads(int p,int x){
  static const vector<pair<int,int>> empty;
  int b=(p+7)/8;b+=((phase-b)%stride+stride)%stride;
  if(b*8-p>=2304 || p>front.limit || b-x>=L)return empty;
  if(b*8-p>=3){
   int t=(front.peek(p)>>1)&3;
   if(t==1||t==3||(t==0&&b*8-p>=42))return empty;
  }
  auto it=damaged_heads.find({p,x});
  if(it!=damaged_heads.end())return it->second;
  need(damaged_heads.size()<450000,"header count");
  return patch_header(p,x);
 }
 void wave(int p,Labels&bucket){
  for(auto&[x,labels]:bucket){
   // The immediate next header is checked by leftprobe; a later
   // header may be reached through earlier intact blocks.
   for(const auto&[k,b]:check_heads(p,x)){
    auto it=labels.find(k);
    if(it!=labels.end())for(int a:it->second)if(groups.find({p,x,k})==groups.end()||!same_test.count({a,x,b})){
     htests++;check(a,x,b);
    }
   }
  }
  label++;need(label<50000,"block limit");passes++;
  try{active.header(front,p);}catch(const runtime_error&){return;}
  int end=active.end;set<int>covered;
  if(!active.type&&active.last){stored_join(p/8,end/8,bucket);return;}
  if(!active.type)active.end-=G*8;
  int y=(p+7)/8;y+=((phase-y)%stride+stride)%stride;
  int h=0,minimum=0;
  while(p<=front.limit&&h<=N){
   need(++inspected<50000000LL,"physical sweep budget");
   int q=p;if(!active.type)active.end=end;
   Cmd c=active.decode(front,q);
   if(!active.type)active.end=end-G*8;
   if(y<=M && y*8>=p && y*8<q){
    for(auto&[x,labels]:bucket){
     int b=y-x;if(b<0||b>L)continue;
     need(++rights<25000000,"right trials");
     int u=p;Cmd mid={0,0,0};
     if(p!=y*8){
      B saved[12];memcpy(saved,front.v.data()+y,12);
      memcpy(front.v.data()+y,front.v.data()+b+G,12);
      mid=active.decode(front,u);
      memcpy(front.v.data()+y,saved,12);
     }
     u-=x*8;
     if(u<0||u>tail.limit||mid.sym<0)continue;
     int K=-1;
     if(mid.sym==256){
      int v=active.last?(u>tail.limit-8?0:-1):suffix_block(u);
      K=v<0?-1:nodes[v].k;mid={0,0,0};
     }else{
      if(active.type)K=remain(u);
      else{
       int e=end-x*8;
       if(e>=u&&e<=tail.limit){
        int v=active.last?(e>tail.limit-8?0:-1):suffix_block(e);
        if(v>=0)K=nodes[v].k-(e-u)/8;
       }
      }
     }
     int k=K-h-mid.len;
     if(k<minimum||k+h<mid.dist)continue;
     auto it=labels.find(k);
     if(it!=labels.end()){
      if(!active.type){
       if(covered.insert(x).second){matched++;cross(it->second,x,b,end/8-x);}
      }else{matched++;for(int a:it->second)check(a,x,b);}
     }
    }
    y+=stride;
   }
   if(c.sym<0||q>front.limit)return;
   if(c.sym==256){
    if(active.last)return;
    auto&dst=agenda[q];
    for(auto&[x,labels]:bucket)for(auto&[k,starts]:labels)if(k>=minimum&&k+h<=N&&q<=(L+x)*8){
     auto&t=dst[x][k+h];t.insert(t.end(),starts.begin(),starts.end());
     sweep+=starts.size();need(sweep<20000000,"label budget");
    }
    return;
   }
   minimum=max(minimum,c.dist-h);
   h+=c.len;p=q;
  }
 }
 // Cache a sparse certificate (end bit, output increment, minimum history).
 // This is independent of x, unlike an inflate checkpoint. Limit applies only
 // after the query: a too-long path for this split can be valid for another.
 struct Cert{int tid=0,exit=-1,len=0,hist=0;};
 struct Mark{int index,len,hist;};
 vector<Cert> book;vector<Mark> marks;
 int tid=0,control=0;long long reuse=0;
 unordered_map<int,int> headers;
 bool route(int &p,int &k,int stop){
  if(control==2){
   while(p<=stop&&k<=N){
    need(++middle<1200000000LL,"middle budget");
    Cmd c=active.decode(front,p);if(c.sym<0||c.dist>k)return false;
    if(c.sym==256)return true;
    k+=c.len;
   }
   return false;
  }
  marks.clear();int delta=0,low=0;Cert tailcert{tid,-1,0,0};
  while(p<=front.limit){
   if((p&31)==0){
    auto&item=book[p>>5];
    if(item.tid==tid){tailcert=item;reuse++;break;}
    marks.push_back({p>>5,delta,0});
   }
   need(++middle<1200000000LL,"middle budget");
   Cmd c=active.decode(front,p);
   if(c.sym<0)break;
   if(c.sym==256){if(p<=front.limit)tailcert.exit=p;break;}
   if(marks.empty())low=max(low,c.dist-delta);
   else{auto&r=marks.back();r.hist=max(r.hist,c.dist-(delta-r.len));}
   delta+=c.len;
   if(delta>N)return false;
  }
  if(tailcert.exit<0){for(auto&m:marks)book[m.index]=tailcert;return false;}
  int length=delta+tailcert.len;
  for(auto it=marks.rbegin();it!=marks.rend();++it){
   int n=delta-it->len;tailcert.hist=max(it->hist,tailcert.hist-n);
   tailcert.len+=n;delta=it->len;book[it->index]=tailcert;
  }
  if(k<max(low,tailcert.hist-delta))return false;
  k+=length;p=tailcert.exit;return p<=stop&&k<=N;
 }
 // Walk the first spliced code stream until its next unbroken dynamic or stored header.
 // Only syntax/length: no prefix copy and no speculative dictionary materialization.
 void leftprobe(int a,int x,int p,int k){
  probes++;
  int end=(L+x)*8;
  if(!active.type){
   int d=active.end-p;
   if(d<0)return;
   k+=d/8;p=active.end+8*x;
  }else{
   int join=a+x;
   if(p<a*8){
    B keep[12];memcpy(keep,front.v.data()+a,12);memcpy(front.v.data()+a,front.v.data()+join,12);
    Cmd c=active.decode(front,p);
    memcpy(front.v.data()+a,keep,12);p+=8*x;
    if(c.sym<0||c.dist>k)return;
    if(c.sym==256)goto pivot;
    k+=c.len;
   }else p=join*8;
   if(!route(p,k,end))return;
  }
 pivot:
  if(p<=end&&k<=N)for(const auto&[required,b]:check_heads(p,x))if(k==required&&b>a){
   same_test.insert({a,x,b});htests++;check(a,x,b);
  }
  if(p+3>end||k>N || ((front.peek(p)>>1)&1)!=0)return;
  auto it=headers.find(p);int u=p;
  if(it==headers.end()){
   try{tmp.header(front,u);}catch(const runtime_error&){u=-1;}
   headers[p]=u;
  }else u=it->second;
  if(u<0||u>end)return;
  groups[{p,x,k}].push_back(a);splits++;
  need(splits<80000,"pivot load");
 }
 void scan(){
  int p=0,k=0;
  while(p<L*8&&k<=N){
   try{active.header(front,p);}catch(const runtime_error&){return;}
   if(active.last)return;
   tid++;
   int a=(p+7)/8;a+=((phase-a)%stride+stride)%stride;
   while(p<=L*8&&k<=N){
    int q=p;Cmd c=active.decode(front,q);
    if(a<L && a*8>=p && a*8<q){
     for(int x=stride;x<G;x+=stride)leftprobe(a,x,p,k);
     a+=stride;
    }
    if(c.sym<0||c.dist>k||q>L*8)return;
    p=q;if(c.sym==256)break;k+=c.len;
   }
  }
 }
 void solve(const string&file,int n,U crc,int g,int step,int start,int forced){
  ifstream f(file,ios::binary|ios::ate);need(f.good()&&f.tellg()<=24000000,"file");
  M=f.tellg();G=g;L=M-G;N=n;stride=step;phase=start;want=crc;
  need(L>=2&&L<=2000000&&N>=0&&N<=5000000&&stride>=64&&stride<=32768&&phase>=0&&phase<stride&&G>=2*stride&&G%stride==0,"limits");
  front.v.resize(M+24);front.limit=M*8;f.seekg(0);f.read((char*)front.v.data(),M);need(f.good(),"read");
  tail.limit=L*8;tail.v.assign(front.v.begin()+G,front.v.end());out.resize(N+1);
  long long c=(L-phase)/stride+1;
  pairs=c*(c-1)/2*(G/stride-1);
  if(!forced&&pairs<=50000&&pairs*(N+L+1LL)<9000000000LL){
   complete=true;
   for(int a=phase;a<L;a+=stride)for(int b=a+stride;b<=L;b+=stride)for(int x=stride;x<G;x+=stride)check(a,x,b);
  }else{
   need(c*(G/stride-1)<3000000,"grid budget");
   lookup.resize(tail.limit+1);stamp.resize(tail.limit+1);
   nodes.push_back({-1,-1,-1,-1,0,N,{0,0,0}});
   control=forced;if(control!=2)book.resize((front.limit>>5)+1);
   scan();
   if(!forced&&groups.empty()&&pairs<=1000000&&pairs*(N+L+1LL)<1000000000LL){
    complete=true;
    for(int a=phase;a<L;a+=stride)for(int b=a+stride;b<=L;b+=stride)for(int x=stride;x<G;x+=stride)check(a,x,b);
    return;
   }
   for(const auto&entry:groups){
    auto [p,x,k]=entry.first;agenda[p][x][k]=entry.second;
   }
   while(!agenda.empty()){auto it=agenda.begin();wave(it->first,it->second);agenda.erase(it);}
  }
 }
};
#ifndef DUO_LIBRARY
int main(int argc,char**argv){
 try{
  need(argc>=7,"duo file N crcHex G stride phase [0=auto|1=pivot|2=pivot_uncached_left|3=pivot_direct_pairs]");
  auto t=chrono::steady_clock::now();
  Double e;e.solve(argv[1],stoi(argv[2]),(U)stoul(argv[3],nullptr,16),stoi(argv[4]),stoi(argv[5]),stoi(argv[6]),argc>=8?stoi(argv[7]):0);
  sort(e.hits.begin(),e.hits.end());e.hits.erase(unique(e.hits.begin(),e.hits.end()),e.hits.end());
  cout<<"{\"triples\":"<<e.pairs<<",\"htries\":"<<e.htries<<",\"htests\":"<<e.htests<<",\"hops\":"<<e.hops<<",\"left_trials\":"<<e.probes<<",\"middle_ops\":"<<e.middle<<",\"reuse\":"<<e.reuse<<",\"groups\":"<<e.groups.size()<<",\"splits\":"<<e.splits<<",\"right_trials\":"<<e.rights<<",\"matched\":"<<e.matched<<",\"passes\":"<<e.passes<<",\"decodes\":"<<e.decodes<<",\"zlib\":"<<e.tests<<",\"rectangles\":"<<e.rectangles<<",\"area\":"<<e.area<<",\"axis\":"<<e.axis<<",\"prefix_crc\":"<<e.pref<<",\"suffix_crc\":"<<e.post<<",\"joined\":"<<e.joined<<",\"scope\":\""<<(e.complete?"full_grid":"pivot_and_header")<<"\""<<",\"ms\":"<<chrono::duration<double,milli>(chrono::steady_clock::now()-t).count()<<",\"hits\":[";
  for(size_t i=0;i<e.hits.size();i++){auto v=e.hits[i];cout<<(i?",":"")<<"["<<v[0]<<","<<v[1]<<","<<v[2]<<"]";}
  cout<<"]}\n";return 0;
 }catch(const exception&e){cerr<<"inconclusive: "<<e.what()<<"\n";return 2;}
}
#endif
