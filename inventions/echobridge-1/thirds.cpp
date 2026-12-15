// Special-purpose control: assume three near-equal on-disk parts.
// Does not know x; reuses one inflate checkpoint and tries all splits.
#include <vector>
#include <string>
#include <iostream>
#include <fstream>
#include <chrono>
#include <zlib.h>
using namespace std;
int main(int argc,char**v){
 if(argc!=8)return 2;
 ifstream f(v[1],ios::binary|ios::ate);if(!f.good()||f.tellg()>24000000)return 2;
 int M=f.tellg(),n=stoi(v[2]),g=stoi(v[4]),s=stoi(v[5]),start=stoi(v[6]),total=stoi(v[7]);
 unsigned crc=stoul(v[3],nullptr,16);
 if(n<0||n>5000000||g<=0||g>=M||s<1||s>32768||g%s||start<0||total<=0||total>24000000||start>total)return 2;
 int part=(total+s-1)/s/3*s,a=part-start,b=a+part;
 if(a<=0||b>=M-g)return 2;
 vector<unsigned char>d(M),out(n+1);f.seekg(0);f.read((char*)d.data(),M);if(!f.good())return 2;
 auto t=chrono::steady_clock::now();
 z_stream first{};if(inflateInit2(&first,-15)!=Z_OK)return 2;
 first.next_in=d.data();first.avail_in=a;first.next_out=out.data();first.avail_out=n+1;
 vector<int> hits;
 if(inflate(&first,Z_NO_FLUSH)==Z_OK&&first.avail_in==0){
  for(int x=s;x<g;x+=s){
   z_stream q{};if(inflateCopy(&q,&first)!=Z_OK)return 2;
   q.next_in=d.data()+a+x;q.avail_in=b-a;
   if(inflate(&q,Z_NO_FLUSH)==Z_OK&&q.avail_in==0){
    q.next_in=d.data()+b+g;q.avail_in=M-g-b;
    if(inflate(&q,Z_FINISH)==Z_STREAM_END&&q.total_in==unsigned(M-g)&&q.total_out==unsigned(n)&&crc32(0,out.data(),n)==crc)hits.push_back(x);
   }
   inflateEnd(&q);
  }
 }
 inflateEnd(&first);
 cout<<"{\"ms\":"<<chrono::duration<double,milli>(chrono::steady_clock::now()-t).count()<<",\"hits\":[";
 for(size_t i=0;i<hits.size();i++)cout<<(i?",":"")<<"["<<a<<","<<hits[i]<<","<<b<<"]";
 cout<<"]}\n";
}