"""Independent archive and fault checks; run from the delivery folder. No network."""
import sys,json,csv,zipfile,io,hashlib
from pathlib import Path
root=Path(__file__).resolve().parent;E=root/'证据'
sys.path[:0]=[str(root),str(E)]
import q8,two
def check(x,why):
 if not x:raise AssertionError(why)
def sha(d):return hashlib.sha256(d).hexdigest()
def badtest(old,t,parts,log):
 def run(variant,slot,target):
  attempted=[]
  def get(a,b):
   d=parts[(a,b)]
   pos=len(attempted);attempted.append((a,b))
   if pos==slot:
    if variant=='short':return d[:-1]
    if variant=='timeout':raise TimeoutError()
    if variant=='change':return d[:len(d)//2]+bytes([d[len(d)//2]^1])+d[len(d)//2+1:]
   return d
  try:
   x,u=q8.rebuild(old,t['size'],target,get)
  except Exception as ex:
   if variant in ('timeout','short'):check(len(attempted)==slot+1 and isinstance(ex,OSError),'隐式重试')
   if variant in ('hash','change'):check(isinstance(ex,q8.Stop) and len(attempted)==len(log),'非预期拒绝')
   return
  raise AssertionError('负测未拒绝')
 for typ in ('short','timeout'):
  for i in range(len(log)):run(typ,i,t['sha'])
 run('change',len(log)-1,t['sha'])
 run('hash',-1,'0'*64)
 return len(log)*2+2
def main():
 rows={r['to']:r for r in csv.DictReader((E/'results_all.csv').open(encoding='utf-8-sig'))}
 alt={r['version']:r for r in csv.DictReader((E/'two.csv').open(encoding='utf-8-sig'))}
 trace={r['target']['version']:r for r in json.loads((E/'original_traces.json').read_text('utf8'))}
 total=n=k=f=0
 for chain in json.loads((root/'plan.json').read_text('utf8')):
  old=(root/'samples'/chain[0]['file']).read_bytes()
  for p,t in zip(chain,chain[1:]):
   check(sha(old)==p['sha'],'旧包被改动')
   v=t['version'];r=rows[v];q=trace[v]
   check(p==q['old'] and t==q['target'] and r['target_sha']==t['sha'],'元数据冲突')
   parts={};hits=[]
   for item in q['trace']:
    a,b=item['l'],item['r']
    d=(root/'samples'/v/f'{a}_{b}.bin').read_bytes()
    check(item['status']==206 and item['range']==f"bytes {a}-{b-1}/{t['size']}" and sha(d)==item['sha'] and len(d)==b-a,'区间证据')
    parts[(a,b)]=d
   def read(x,y):
    hits.append((x,y))
    return parts[x,y]
   result,u=q8.rebuild(old,t['size'],t['sha'],read)
   check(len(result)==t['size'] and sha(result)==t['sha'] and u['route']==r['auto_path'],'输出不同')
   check(hits==list(parts) and u['log']==q['stats']['log'] and all(d==result[a:b] for (a,b),d in parts.items()),'请求记录不符')
   check(len(hits)==int(r['auto_requests'])<=10 and sum(map(len,parts.values()))==int(r['auto_bytes']),'计量')
   with zipfile.ZipFile(io.BytesIO(result)) as z:check(z.testzip() is None,'成员CRC')
   if v=='1.42.40':f+=badtest(old,t,parts,hits)
   if '--compare' in sys.argv:
    for pol in ['baseline','literal','fixed','no_transfer','two']:
     obj=two if pol=='two' else q8
     y,st=obj.rebuild(old,t['size'],t['sha'],lambda a,b:result[a:b],'auto' if pol=='two' else pol)
     check(y==result and st['bytes']==int(alt[v]['bytes'] if pol=='two' else r[pol+'_bytes']),'对照未复现')
   total+=u['bytes'];n+=1;k+=len(parts);old=result
 print('完整包与 ZIP 成员校验通过：',n,'；区间：',k,'；字节：',total,'；故障拒绝：',f)
if __name__=='__main__':main()