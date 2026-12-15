// Input: two endpoint values at every switch. Output: byte lane pairs.
#include <algorithm>
#include <vector>
#include <cstdint>
#include <utility>
using namespace std;
using U=uint32_t;using B=uint8_t;
extern "C" __declspec(dllexport) int palette(int n,const B* base,const B* other,B* A,B* B2,int strategy){
 if(n<1||n>16384||!base||!other||!A||!B2)return -1;
 int load[256]={},res[256]={};int p=0,spill=0;
 for(int i=0;i<n;i++)if(base[i]!=other[i])res[base[i]]++;
 for(int i=0;i<n;i++){
  if(base[i]==other[i]){A[i]=B2[i]=base[i];continue;}
  int x=base[i];res[x]--;
  if(strategy==1){A[i]=(B)i;B2[i]=(B)(i+(i>>8)+1);continue;}
  if(load[x]==255){
   while(p<256&&load[p]+res[p]>=255)p++;
   if(p==256)return -1;
   x=p;spill++;
  }
  A[i]=x;B2[i]=(x+(++load[x]))&255;
 }
 return spill;
}
static U tick(U a){return (a>>1)^(0xedb88320u&(0u-(a&1)));}
extern "C" __declspec(dllexport) int scan_events(int n,const B* base,const B* other,const B* A,const B* B2,
 int m,const B* O1,const B* O2,U* dif,U* repair){
 if(n<1||n>16384||m<n||m>33554432||!base||!other||!A||!B2||!O1||!O2||!dif||!repair)return -1;
 // Index only active off-diagonal symbols. A and B2 never coincide on an event.
 vector<uint16_t> map(65536);
 for(int i=0;i<n;i++){
  if(A[i]==B2[i]){if(A[i]!=base[i]||A[i]!=other[i])return -1;continue;}
  int j=A[i]*256+B2[i];
  if(map[j]||base[i]==other[i])return -1;
  map[j]=1+i;
 }
 U a=1,fix=0;int changed=0;
 for(int i=m-1;i>=0;i--){
  if(O1[i]==O2[i]){for(int j=0;j<8;j++)a=tick(a);continue;}
  int u=(int)map[O1[i]*256+O2[i]]-1;
  if(u<0)return -1;
  int x=base[u]^other[u],y=base[u]^O1[i];changed+=y!=0;
  U s=0;
  for(int j=7;j>=0;j--){
   a=tick(a);s^=a&(0u-((x>>j)&1));fix^=a&(0u-((y>>j)&1));
  }
  dif[u]^=s;
 }
 *repair=fix;
 return changed;
}