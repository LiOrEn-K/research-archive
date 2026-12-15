// A direct 16-bit dependency decoder for one complete Huffman block.
// The table reader is from our stage II; this is not the rapidgzip binary.
#include "codebook.hpp"
extern "C" __declspec(dllexport) int tagged(B*d,int n,int pos,int stop,int N,B*base,int*pairs){
 try {
  if(!d||!base||!pairs||n<1||n>4000000||N<1||N>4000000||pos<0||pos>7||stop>8*n)return -1;
  Bits b;b.v.assign(d,d+n);b.v.resize(n+8);b.limit=stop;
  Block h;b.get(pos,1);h.type=b.get(pos,2);need(h.type==1||h.type==2,"Huffman only");h.table(b,pos);
  vector<uint16_t>w(N);
  int o=0;
  while(pos<stop){
   auto a=h.read(b,pos);
   if(a.sym<0||pos>stop)return -1;
   if(a.sym==256){
    if(o!=N||pos!=stop)return -1;
    int k=0;
    for(int j=0;j<N;j++){
     base[j]=B(w[j]);
     if(w[j]>=256){pairs[2*k]=j;pairs[2*k+1]=w[j]-256;k++;}
    }
    return k;
   }
   if(o+a.len>N)return -1;
   if(a.sym<256)w[o++]=a.sym;
   else for(int t=0;t<a.len;t++){
    int source=o-a.dist;
    w[o++]=source<0?256+32768+source:w[source];
   }
  }
 }catch(...){return -1;}
 return -1;
}