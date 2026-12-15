"""在已选出的 29 个增益位置逐一核验，另查 32 个边界位置。筛选基于既有记录，不是新盲测。"""
import sys,hashlib,collections
from 新增反证 import D,helper,plain,hd,must,json,zipfile
import brute,lens
from 离线重跑 import read,home,extra,contexts
def fast(b,a,d,md):
 ctx=next(contexts(b,[len(b)]))[1];stat=collections.Counter()
 hits=[(b+x+a,'F1',note)for x,note in lens.solve(b,a,d,ctx,stat,True)]
 return home.verify(hits,md)[0],stat
def main():
 rows=read('D11.jsonl')+read('J22.jsonl')
 with zipfile.ZipFile(D/'试验材料.zip')as f:
  docs={r['sha']:r for r in json.loads(f.read('cases.json'))}
  for g in ('D11','J22'):
   base=read('../简法/ordinary.jsonl'if g=='D11'else 'J22_enum.jsonl')
   ctrl={(v['sha'],v['c']):v for v in base}
   must(set(ctrl)=={(r['sha'],t['c'])for r in rows if docs[r['sha']]['group']==g for t in r['items']if extra(t)})
   stats=collections.Counter()
   for (sha,c),v in ctrl.items():
    x=docs[sha];old=f.read(x['old']);d=plain(old);ref=f.read(sha)
    must(hd(old)==x['old']and hd(ref)==sha and c in x['cuts'])
    b,a=ref[:c],ref[c+512:];md=x['md5']
    out,s=fast(b,a,d,md);must(out==ref)
    stats.update(s)
    if '--slow'in sys.argv:
     helper.edits=brute.generic
     block,m=helper.recover(b,a,d,md)
     must((block==ref[c:c+512])==v['exact']and (block is None or b+block+a==ref))
     must(v['counts']['attempts']==m['counts']['attempts'])
     print(g,c,v['path'],v['exact'],flush=True)
   print(g,len(ctrl),'处均重建原件；相位与对齐组合',stats['branches'],'有效映射',stats['maps'],'通过余式筛选、进入重编码',stats['crc_pass'])
 with zipfile.ZipFile(D/'边缘材料.zip')as f:
  docs={r['sha']:r for r in json.loads(f.read('cases.json'))}
  n=k=0
  for row in read('J22_edge.jsonl'):
   x=docs[row['sha']];ref=f.read(row['sha']);old=f.read(row['donor'])
   must(hd(ref)==row['sha']and hd(old)==row['donor']and 6000<=min(len(ref),len(old))<6144)
   for t in row['items']:
    c=t['c'];shots=list(home.search([ref[:c],ref[c+512:]],old))
    got=home.verify(shots,x['md5'])[0]
    must((got==ref)==t['home']and (got is None or got==ref))
    must(home.verify(shots,'0'*64)[0]is None)
    n+=1;k+=int(got is not None)
  must((n,k)==(32,20));print('边界补测：',n,'处，找回',k,'处，错误摘要全部拒绝')
if __name__=='__main__':main()