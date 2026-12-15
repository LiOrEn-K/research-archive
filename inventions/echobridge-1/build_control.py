from pathlib import Path
p=Path(__file__).resolve().parent
src=(p/'duo.cpp').read_text(encoding='utf8')
a='''   for(const auto&entry:groups){
    auto [p,x,k]=entry.first;agenda[p][x][k]=entry.second;
   }
   while(!agenda.empty()){auto it=agenda.begin();wave(it->first,it->second);agenda.erase(it);}'''
b='''   // Control: partition by the first inserted length x before sweeping.
   map<int,map<int,Labels>> separated;
   for(const auto&entry:groups){
    auto [p,x,k]=entry.first;separated[x][p][x][k]=entry.second;
   }
   for(auto&item:separated){
    agenda.swap(item.second);
    while(!agenda.empty()){auto it=agenda.begin();wave(it->first,it->second);agenda.erase(it);}
   }'''
assert src.count(a)==1
src=src.replace(a,b).replace('passes++;','passes++;').replace('50000000LL,"physical sweep','1200000000LL,"physical sweep').replace('550000000LL','2000000000LL')
(p/'separated.cpp').write_text(src,encoding='utf8')