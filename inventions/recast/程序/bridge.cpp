// Windows x64. Outer CRC projection is held fixed across inner phases.
#include "lens.cpp"
using Item=pair<U,int>;
static vector<Item> track(const Matrix* m,int n,const B* d,int delta){
 vector<Item> v;v.reserve(n+1);U val=0;
 for(int i=0;i<n;i++)val^=m[i](d[i+delta]);
 v.emplace_back(val,0);
 for(int i=0;i<n;i++)if(d[i]!=d[i+delta]){
  val^=m[i](d[i]^d[i+delta]);v.emplace_back(val,i+1);
 }
 return v;
}
extern "C" __declspec(dllexport) int bridge(int n,const Matrix* map,U goal,const B* hist,int hl,
 const int* mid,int t,const B* donor,int dn,int a,int e,int* out,int lim,int* stats,int brute){
 if(n<1||n>16384||t<1||t>=n||hl<0||hl>32768||dn<n||dn>32768||a<1||
  a+t>=n||e<0||e>dn-n||lim<1||lim>256||!map||!hist||!mid||!donor||!out||!stats)return -1;
 try{
  vector<Matrix> left(map,map+a);
  int links=0;
  for(int j=0;j<t;j++){
   int v=mid[j],u=v+a;auto &w=map[a+j];
   if(v>=0){if(v>255)return -1;goal^=w(v);}
   else if(u<0){if(hl+u<0)return -1;goal^=w(hist[hl+u]);}
   else {for(int k=0;k<8;k++)left[u].bit[k]^=w.bit[k];links++;}
  }
  int z=a+t;
  auto A=track(left.data(),a,donor,e),B2=track(map+z,n-z,donor+z+e,dn-n-e);
  int count=0;
  auto save=[&](int i,int j){if(count<lim){out[2*count]=i;out[2*count+1]=j;count++;}};
  if(brute){
   // Exhaustive comparison using the same fully projected, de-duplicated tracks.
   for(auto p:A)for(auto q:B2)if((p.first^q.first)==goal)save(p.second,q.second);
  }else{
   int sz=1;while(sz<2*(int)A.size())sz*=2;
   vector<int> start(sz,-1),link(A.size());
   for(int i=0;i<(int)A.size();i++){int k=A[i].first&(sz-1);link[i]=start[k];start[k]=i;}
   for(auto q:B2){
    U w=q.first^goal;
    for(int k=start[w&(sz-1)];k>=0;k=link[k])if(A[k].first==w)save(A[k].second,q.second);
   }
  }
  stats[0]=(int)A.size();stats[1]=(int)B2.size();stats[2]=links;
  return count;
 }catch(...){return -1;}
}