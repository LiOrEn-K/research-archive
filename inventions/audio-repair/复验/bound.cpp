// Test matching feasibility on ALL source/destination classes; no audio.
#include <cstdio>
#include <cstring>
#include <algorithm>
#include <cstdlib>
using namespace std;
int q,n,d,own[256],seen[256],edges[256][256],deg[256],v[256][256][4],epoch=0;
bool aug(int u){
 for(int k=0;k<deg[u];k++){
   int z=edges[u][k];if(seen[z]==epoch)continue;seen[z]=epoch;
   if(own[z]<0 || aug(own[z])){own[z]=u;return true;}
 }return false;
}
int main(int argc,char**argv){
 if(argc!=3)return 2;
 q=atoi(argv[1]);d=atoi(argv[2]);if(q<2||q>16||d<0||d>=q)return 2;n=q*q;
 for(int g=0;g<n;g++)for(int i=0;i<n;i++){
  int *p=v[g][i];p[2]=i/q;p[3]=i%q;p[0]=(g/q+p[2]+2*p[3])%q;p[1]=(g%q+5*q-2*p[2]-3*p[3])%q;
 }
 int cases=0,mind=n;
 for(int g=0;g<n;g++)for(int h=g+1;h<n;h++){
   memset(own,-1,sizeof(own));memset(deg,0,sizeof(deg));
   for(int i=0;i<n;i++){
    int *a=v[g][i];
    for(int j=0;j<n;j++){int *b=v[h][j];
     if(abs(a[2]-b[2])<=d && abs(a[3]-b[3])<=d && abs(a[0]-b[0])<=d && abs(a[1]-b[1])<=d)edges[i][deg[i]++]=j;
    }mind=min(mind,deg[i]);
    ++epoch;if(!aug(i)){printf("q=%d d=%d FAIL g=%d h=%d i=%d degree=%d\n",q,d,g,h,i,deg[i]);return 1;}
   }++cases;
 }
 printf("q=%d d=%d PASS %d unordered distinct pairs (same-group identity); min forward degree %d\n",q,d,cases,mind);
}
