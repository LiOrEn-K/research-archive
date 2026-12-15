"""Generate a range-restricted copy of EB14; source engine stays untouched.
The first gap has been removed before this call. With the wrapper's limits,
a = left-mid and P = left+G, so the only legal cuts are a<c and c+u<=P.
"""
from pathlib import Path
import hashlib,sys
raw=Path(sys.argv[1]).read_bytes()
if hashlib.sha256(raw).hexdigest()!='0ffb4a940cef837d1c4990a3d265070c619992c68ff2bd93d363cab9c4e47158':raise RuntimeError('different EB14 version')
src=raw.decode().replace('\r\n','\n')
def patch(old,new):
 global src
 if src.count(old)!=1:raise RuntimeError(old)
 src=src.replace(old,new)
patch('struct Sets{','''struct Sets{
 int*matrix=nullptr;
 void witness(int c,int skip,int length){
  need(matrix&&c>0&&c<=15*G&&skip>0&&skip<=64*G&&length>=G&&length<=15*G,"matrix");
  int &q=matrix[(c/G)*65+skip/G];
  int bit=1<<(length/G);
  need((q&bit)==0,"repeated prefix");q|=bit;
 }''')
patch('  m[CUTS]++;','''  if(sets&&!sets->capturing&&cut+G<n)sets->witness(sets->first,sets->bias,cut-sets->first);
  m[CUTS]++;''')
patch('int seek14(', 'int bound18(')
patch('int*out,int room){','''int*out,int room,int*matrix){
 if(!matrix||way!=14||left>15*G||gap1>64*G||mid>=left||mid%G)return -1;
 fill(matrix,matrix+16*65,0);''')
patch('Sets sets;I a[NS]','Sets sets;sets.matrix=matrix;I a[NS]')
patch('int size=min(n-start,mid+64);','int size=min(n-start,left+G-c+64);')
patch('int(patch.size()),c+mid,gap2','int(patch.size()),left+G,gap2')
patch('if(edge>c+off+mid||','if(edge>off+left+G||')
patch('int c=reverseOrder?reach+G-ii:ii;','int c=reverseOrder?reach+G-ii:ii; if(c<=left-mid)continue;')
patch('sets.add(h,ref.fin,edge-off,bit-8*off,total,d+off);','sets.witness(c,off,edge-off-c);sets.add(h,ref.fin,edge-off,bit-8*off,total,d+off);')
dst=Path(sys.argv[2])
with dst.open('xb')as f:f.write(src.encode())