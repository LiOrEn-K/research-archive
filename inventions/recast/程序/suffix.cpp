// Independent DEFLATE suffix parser, records relative-address use in actual copies.
#include "codebook.hpp"
extern "C" __declspec(dllexport) int suffix(const B*tail,int nt,int skip,int last,const B*lit,const B*dis,int budget,int* output,int cap){
 if(!tail||!lit||!dis||nt<1||nt>(1<<22)||skip<0||skip>47||last<0||last>1||budget<1||budget>33554432||!output||cap<1||cap>131072)return -1;
 try{
  Bits bits;bits.v.assign(tail,tail+nt);bits.v.resize(nt+16);bits.limit=nt*8;
  Block h{};h.type=2;h.L.assign(lit,lit+288);h.D.assign(dis,dis+32);
  h.hx.build(h.L);h.hy.build(h.D);
  int pos=skip;bool fin=last;
  int n=0;
  while(true){
   if(h.type==0){
    pos=(pos+7)&~7;int len=bits.get(pos,16);
    if((len^bits.get(pos,16))!=65535||len>budget-n||pos+len*8>bits.limit)return -1;
    for(int j=0;j<len;j++)if(n+j<cap)output[n+j]=bits.v[(pos/8)+j];
    n+=len;pos+=8*len;
   }else{
    while(true){
     if(pos>=bits.limit)return -1;
     Cmd t=h.read(bits,pos);
     if(pos>bits.limit||t.sym<0)return -1;
     if(t.sym==256)break;
     if(t.len>budget-n)return -1;
     if(n<cap){
      if(t.dist){
       for(int j=n;j<min(n+t.len,cap);j++){int u=j-t.dist;output[j]=u<0?u:output[u];}
      }else output[n]=t.sym;
     }
     n+=t.len;
    }
   }
   if(fin)break;
   fin=bits.get(pos,1);h.type=bits.get(pos,2);
   if(h.type==3)return -1;
   if(h.type)h.table(bits,pos);
  }
  if((pos+7)/8!=nt)return -1;
  return n;
 }catch(...){return -1;}
}