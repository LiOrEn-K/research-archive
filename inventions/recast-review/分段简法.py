"""复核先前展示的真实分界点。事后对照，不用 DEFLATE 后文回指或相位推算。"""
from 新增反证 import D,helper,plain,hd,must,json,collections
def candidates(b,a,d):
 ctx=next(helper.contexts(b,[len(b)]))[1]
 if not ctx:return
 bit,H,table,_=ctx
 keep=8*len(b)-bit
 lo=int.from_bytes(b[bit//8:],'little')>>(bit%8);hi=int.from_bytes(a[:8],'little')
 pos=0
 for j in range(24):
  if len(H)<24:return
  i=d.find(H[-24:],pos)
  if i<0:return
  pos=i+1
  buf=d[i+24:i+24+6144]
  # Remove any span 1..512 between two identical ASCII punctuation delimiters.
  from string import punctuation
  at=collections.defaultdict(list)
  for end,value in enumerate(buf[:3584]):
   if value not in punctuation.encode():continue
   for start in at[value]:
    if end-start>512:continue
    hyp=buf[:start]+buf[end:]
    piece=helper.closebit(helper.transcribe(H,hyp,9),table,keep+4096,keep,lo,hi)
    yield (b+piece[0]+a if piece else None),(start,end)
   if end<3072:at[value].append(end)
def run():
 root=D.parents[1]/'再铸'
 meta=next(r for r in json.loads((root/'实测/分段反例.json').read_text('utf8')) if r['file'].endswith('/wget.info.gz'))
 ref=meta['expected_sha256'];c=meta['cut']
 raw=(root/'样本/wget.damaged.gz').read_bytes();old=(root/'样本/wget.previous.gz').read_bytes()
 must(hd(old)==meta['old_sha256']and raw[c:c+512]==bytes(512))
 valid=set();tried=0;passed=0;allhits=[]
 for data,span in candidates(raw[:c],raw[c+512:],plain(old)):
  tried+=1
  if data is not None:
   passed+=1
   if hd(data)==ref:
    must(plain(data));valid.add(data);allhits.append(span)
 return dict(attempts=tried,encoded=passed,exact=len(valid)==1,edits=allhits,sha256=hd(next(iter(valid))) if valid else None)
if __name__=='__main__':print(json.dumps(run()))
