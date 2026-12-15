"""Reproduce the ideal directory baseline with the bundled captures, offline."""
from pathlib import Path
import sys,csv,json,tempfile
R=Path(__file__).resolve().parent;E=R/'证据'
sys.path[:0]=[str(R),str(E)]
import q8,censtar
def main():
 rows={r['to']:r for r in csv.DictReader((E/'results_all.csv').open(encoding='utf-8-sig'))}
 count=0
 with tempfile.TemporaryDirectory() as temp:
  d=Path(temp);censtar.DATA=d
  f=d/'inputs';f.mkdir()
  for chain in json.loads((R/'plan.json').read_text('utf8')):
   img=(R/'samples'/chain[0]['file']).read_bytes()
   for j,t in enumerate(chain):
    v=t['version']
    if j:img,_=q8.rebuild(img,t['size'],t['sha'],lambda a,b:(R/'samples'/v/f'{a}_{b}.bin').read_bytes())
    if q8.sha(img)!=t['sha']:raise RuntimeError('摘要不符')
    if not (Path(t['file']).name==t['file'] and all(k in '0123456789.' for k in v)):raise RuntimeError('路径异常')
    (f/('awscli_'+v+'.json')).write_text(json.dumps(t),'utf8')
    (f/t['file']).write_bytes(img)
    if not j:continue
    p=chain[j-1]
    a=censtar.run('local','awscli',p['version'],v)
    if int(rows[v]['directory_ideal'])!=a['CENstar']:raise RuntimeError('对照不符')
    count+=1
    (f/p['file']).unlink()
 print('理想目录对照复现：',count)
if __name__=='__main__':main()