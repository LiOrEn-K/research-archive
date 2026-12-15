#include "endpoint.cpp"
static U mul(U w,int x){U z=0;for(int j=7;j>=0;j--){w=tick(w);z^=w&(0u-((x>>j)&1));}return z;}
struct Tables{U shift[256];Tables(){for(U i=0;i<256;i++){U x=i;for(int j=0;j<8;j++)x=tick(x);shift[i]=x;}}};
static const Tables table;
extern "C" __declspec(dllexport) int encode(int n,const B*b,const B*c,B*a,B*d){
 if(n<1||n>32768||!b||!c||!a||!d)return -1;
 for(int i=0;i<n;i++){if(b[i]==c[i])a[i]=d[i]=b[i];else{a[i]=i&255;d[i]=a[i]^(128|(i>>8));}}
 return 1;
}
extern "C" __declspec(dllexport) int fast(int n,const B*b,const B*c,const B*a,const B*d,int m,const B*p,const B*q,U*v,U*rev,int oriented){
 if(n<1||n>32768||m<n||m>33554432||!b||!c||!a||!d||!p||!q||!v||!rev)return -1;
 try{
  vector<uint16_t> map;
  if(oriented){
   map.resize(65536);
   for(int i=0;i<n;i++)if(b[i]!=c[i]){
    int key=a[i]*256+d[i];if(a[i]==d[i]||map[key]||(a[i]!=b[i]&&a[i]!=c[i]))return -1;
    map[key]=i+1;
   }
  }
  U r=1,fix=0;
  for(int t=m-1;t>=0;t--){
   if(p[t]!=q[t]){
    int i=oriented?(int)map[p[t]*256+q[t]]-1:(p[t]|((p[t]^q[t]^128)<<8));
    if((unsigned)i>=(unsigned)n)return -1;
    v[i]^=r;
   }
   r=(r>>8)^table.shift[r&255];
  }
  int extra=0;
  for(int i=0;i<n;i++)if(b[i]!=c[i]){
   U w=v[i];v[i]=mul(w,b[i]^c[i]);
   if(a[i]!=b[i]){
    if(oriented)fix^=v[i];else if(a[i]==c[i])fix^=v[i];else {fix^=mul(w,b[i]^a[i]);extra++;}
   }
  }
  *rev=fix;return extra;
 }catch(...){return -1;}
}