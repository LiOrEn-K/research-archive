"""Build a narrow, stronger baseline from the pinned EB10 source, without editing it.
The new modes coalesce only residual prefixes with an unconditional length and bit offset.
Independent outputs and physical provenance are still checked by gzip replay.
"""
from pathlib import Path
import argparse,hashlib,subprocess,sys,shutil,json,os
CPP='4a7e4d50176563e53e2b1f2471e7da21cc23436e181b73d7be7ca78450688944'
PY='a5249582f460029db13cf039d688f6abe5d946413be7357b991a4a179f5e6cea'
BOOK='77bcc27e8ee8fa5cb07b22901efc7657f2e8188605ee835f199bffe88ea99350'
def H(x):return hashlib.sha256(x).hexdigest()
def guard(v,why):
 if not v:raise ValueError(why)
def derive(source,target):
 target.mkdir(exist_ok=False)
 def pinned(name,digest):
  b=(source/name).read_bytes();guard(H(b)==digest,'version '+name);return b.decode('utf8')
 s=pinned('envelope.cpp',CPP);p=pinned('envelope.py',PY)
 (target/'codebook.hpp').write_text(pinned('codebook.hpp',BOOK),'utf8')
 inc=r"""
// Supplementary comparator for EB10. Key 63 means that *every* completion has
// the same landing offset and expansion count. It does NOT imply the same bytes.
uint64_t landing_key(const Block&h,const Left&v) {
 int r=v.residual;
 uint64_t raw=v.word|uint64_t(r);
 auto fixed=[](unsigned phase,unsigned len) {return 63ull|(uint64_t(phase)<<6)|(uint64_t(len)<<12);};
 if(r==0)return fixed(0,0);
 uint64_t p=v.word>>(64-r);
 int a=h.hx.m[p&h.hx.mask],w=a&15,s=(a>>4)-1;
 if(!a)return raw;
 if(w>r){
  if(s<0||s>255)return raw;
  for(int k=int(p);k<=h.hx.mask;k+=1<<r) {
   int q=h.hx.m[k];
   if((q&15)!=w||(q>>4)>256||q==0)return raw;
  }
  return fixed(w-r,1);
 }
 if(s<257||s>285)return raw;
 int e=le[s-257];
 if(w+e>r)return raw;
 int length=lb[s-257]+int((p>>w)&((1u<<e)-1));
 p>>=w+e;r-=w+e;
 auto width=[](int m){
  int z=(m>>4)-1;
  if(z<0||z>29)return -1;
  return (m&15)+(z<4?0:z/2-1);
 };
 int d=h.hy.m[p&h.hy.mask],n=width(d);
 if(n<=r)return raw;
 if((d&15)>r)for(int k=int(p);k<=h.hy.mask;k+=1<<r)
  if(width(h.hy.m[k])!=n)return raw;
 return fixed(n-r,length);
}
"""
 s=s.replace('struct Solver {',inc+'\nstruct Solver {').replace('way>5','way>7')
 s=s.replace('  if(mode==1||mode==3||mode==5){\n   unordered_map<string,size_t>id;', '''  vector<int> forced;
  if(mode==6||mode==7){
   unordered_map<uint64_t,uint64_t> canon;
   unordered_map<uint64_t,size_t> group;
   for(auto a:all){
    uint64_t raw=a->word|uint64_t(a->residual);
    auto [it,newkey]=canon.emplace(raw,raw);
    if(newkey)it->second=landing_key(h,*a);
    uint64_t key=it->second;
    if(!group.count(key)){
     group[key]=grouped.size();grouped.emplace_back();
     forced.push_back((key&63u)==63u?int(key>>6):-1);
    }
    grouped[group[key]].push_back(a);
   }
   stats[FALI]+=group.size();stats[MSK]+=canon.size();
  }else if(mode==1||mode==3||mode==5){
   unordered_map<string,size_t>id;''')
 s=s.replace('if(last&&mode>=3)limits.init','if(last&&mode>=3&&mode!=6)limits.init')
 s=s.replace('   }else if(mode==1||mode==3||mode==5){\n    for(size_t g=0;', '   }else if(mode==1||mode==3||mode>=5){\n    for(size_t g=0;')
 s=s.replace('I needed=quota(decode(*v[0]));','''int fixed=mode>=6?forced[g]:-1;
     I needed=quota(fixed<0?decode(*v[0]):Crossing{fixed&63,fixed>>6,false});''')
 guard('forced[g]'in s and 'else if(mode==1||mode==3||mode>=5)'in s and 'canon.emplace' in s,'edits')
 (target/'proof.cpp').write_text(s,'utf8')
 (target/'proof.py').write_text(p.replace("two=ct.CDLL(str(P/'envelope.dll'))","two=ct.CDLL(str(Path(__file__).resolve().with_name('proof.dll')))"),'utf8')
 subprocess.run(['g++','-Wall','-O3','-std=c++17','-static','-shared','proof.cpp','-o','proof.dll','-lz'],cwd=target,check=True)

def compare(case,proof,plain,prior):
 name,d,args,step,truth=case
 check=prior[name];exp=check['paths_sha256']
 guard(H(d)==check['sha256'] and list(args)==list(check['limits']) and step==check['step'],'fixture drift')
 row=dict(name=name,oracle=exp)
 for mode in (1,3,6,7):
  answer=proof.test(bytes(d),*args,mode,step)
  hits=sorted(map(plain.compact,answer['hits']))
  guard(plain.digest(hits)==exp,(name,mode,'output or provenance'))
  m=answer['metrics']
  for k in ('tried','loads','exact','replays','replayCount'):
   guard(m[k]==check['results'][0][k],(name,mode,k))
  row[str(mode)]={k:m[k]for k in ('tried','loads','pairs','edge_tokens','micro','tokens','skip_pairs','msk','fali','exact','replays','replayCount')}
 return row
def summary(rows):
 return {str(i):{k:sum(row[str(i)][k]for row in rows)for k in rows[0][str(i)]}for i in (1,3,6,7)}
if __name__=='__main__':
 if not __debug__:raise SystemExit('Use standard Python without -O')
 a=argparse.ArgumentParser(description=__doc__)
 a.add_argument('engine',type=Path);a.add_argument('fresh_dir',type=Path)
 a.add_argument('reference_report',type=Path);a.add_argument('output',type=Path)
 a.add_argument('--seven',type=Path,required=True);a.add_argument('--ten',type=Path,required=True)
 a.add_argument('--fedora',type=Path);a.add_argument('--reference',type=Path)
 b=a.parse_args()
 guard(not b.output.exists(),'choose fresh report')
 guard((b.fedora is None)==(b.reference is None),'provide both image and inventory')
 base=b.engine.resolve();work=b.fresh_dir.resolve()
 manifest=json.loads(b.reference_report.read_text())
 guard(manifest['passed'] and manifest['engine']['envelope.cpp']==CPP,'need verified oracle')
 derive(base,work)
 sys.path[:0]=[str(work),str(base),str(b.seven.resolve()),str(b.ten.resolve())]
 import proof,audit_two as fix,audit_envelope as ev
 ev.fix=fix
 guard(H(Path(ev.__file__).read_bytes())==manifest['script']and H(Path(fix.__file__).read_bytes())==manifest['fixtures'],'fixtures')
 groups=[('precision',ev.precision()),('gate',ev.gate_cases()),('controls',fix.manufactured())]
 if b.fedora:groups.append(('fedora',fix.real(b.fedora,b.reference)))
 result=dict(script=H(Path(__file__).read_bytes()),cpp=H((work/'proof.cpp').read_bytes()),reference=H(b.reference_report.read_bytes()))
 for title,cases in groups:
  ref={q['name']:q for q in manifest[title]}
  rows=[compare(c,proof,fix,ref)for c in cases]
  guard(len(rows)==len(ref),title)
  result[title]=rows;result[title+'_total']=summary(rows)
  print(title,len(rows),[(i,v['pairs'],v['edge_tokens'],v['tokens'],v['msk'],v['fali'])for i,v in result[title+'_total'].items()],flush=True)
 tmp=b.output.with_suffix('.tmp')
 with tmp.open('x',encoding='utf8')as f:json.dump(result,f,separators=(',',':'))
 tmp.replace(b.output)
