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


