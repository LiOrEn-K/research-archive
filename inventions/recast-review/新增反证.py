"""事后查漏：看过 Ubuntu 新增处后编制的排版、标点、数字与短语测试。不能算盲测。
给定试验材料，在冻结枚举未复现的 15 处试探；不传切点、相位、根矩阵或目标原文。
"""
from pathlib import Path
import sys,collections,concurrent.futures as cf,json,re,string,hashlib,zipfile,itertools
sys.dont_write_bytecode=True
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent/'简法'))
import replay as helper
from bench import plain,hd,must
def variants(d):
 b=d[:2048]
 # Change the final 1-2 digits of a decimal token or add another element to a list.
 for m in re.finditer(rb'[0-9]+',b):
  j=m.end()
  for num in range(10):
   yield 'number',d[:j-1]+str(num).encode()+d[j:]
   if d[j:j+1]==b' ':yield 'list',d[:j]+b' '+str(num).encode()+d[j:]
  if len(m[0])>=2:
   for num in range(100):yield 'number',d[:j-2]+('%02d'%num).encode()+d[j:]
 for m in re.finditer(rb'(?<=[a-zA-Z])[^a-zA-Z0-9\s](?=[a-zA-Z])',b):
  for x in b'-/._:':
   yield 'punctuation',d[:m.start()]+bytes([x])+d[m.end():]
 # Delete a segment whose two ends have a common two-byte marker.
 index=collections.defaultdict(list)
 for j in range(min(2560,len(d)-1)):
  key=d[j:j+2]
  if key[:1].isalnum():continue
  for i in index[key]:
   if 8<j-i<=512:yield 'same_boundary',d[:i]+d[j:]
  if j<2048:index[key].append(j)
 # Remove one or several entire words, accounting for escaped punctuation.
 for m in re.finditer(rb' (?=[A-Za-z])',b):
  i=m.start()
  for end in itertools.islice(re.finditer(rb'[ \n.\\,;:!?]',d[i+1:i+129]),12):
   j=i+1+end.start()
   if j-i>8:yield 'words',d[:i]+d[j:]
 # Restore a missing terminal letter in a word.
 for m in re.finditer(rb'[a-z]{4,}(?=\s|[.\\,;:!?])',b):
  for x in range(97,123):yield 'word_end',d[:m.end()]+bytes([x])+d[m.end():]
 # Two isolated redundant letters: doubles and letters next to roff escapes.
 marks=sorted(set(m.start()for m in re.finditer(rb'([a-z])(?=\1|\\\()',b)))
 for i,j in itertools.combinations(marks,2):
  yield 'double',d[:i]+d[i+1:j]+d[j+1:]
def trial(pair):
 r,c=pair
 with zipfile.ZipFile(D/'试验材料.zip')as f:
  ref=f.read(r['sha']);old=f.read(r['old'])
 must(hd(ref)==r['sha']and hd(old)==r['old']and c in r['cuts'])
 helper.edits=variants
 got,info=helper.recover(ref[:c],ref[c+512:],plain(old),r['md5'])
 must(got is None or got==ref[c:c+512])
 return dict(sha=r['sha'],path=r['path'],c=c,exact=got is not None,predicted_sha256=hd(got)if got else None,reference_sha256=hd(ref[c:c+512]),**info)
if __name__=='__main__':
 with zipfile.ZipFile(D/'试验材料.zip')as f:db={r['sha']:r for r in json.loads(f.read('cases.json'))}
 cases=[(db[r['sha']],r['c']) for r in map(json.loads,(D/'J22_enum.jsonl').read_text().splitlines()) if not r['exact']]
 out=open(sys.argv[1],'x',encoding='utf8') if len(sys.argv)>1 else None
 with cf.ProcessPoolExecutor(5)as pool:
  rows=list(pool.map(trial,cases))
  for r in rows:
   print(r['path'],r['exact'],r['groups'],r['counts']['attempts'])
   if out:print(json.dumps(r),file=out,flush=True)
  print('exact',sum(r['exact']for r in rows),'of',len(rows),'attempts',sum(r['counts']['attempts'] for r in rows))
 if out:out.close()