"""Alignment census on stored extent metadata. This is not a field failure rate."""
from pathlib import Path
import json,collections,sys
P=Path(__file__).resolve().parent
def grade():
 files=[*sorted(P.glob('数据/*/*inventory.json')),*sorted(P.glob('独立A/*.inventory.json')),*sorted(P.glob('外部C/*.gzip-ref.json')),*sorted(P.glob('外部D/openSUSE-11.4*.inventory.json')),*sorted(P.glob('外部D/openSUSE-12.2*.inventory.json')),*sorted(P.glob('外部E/*.inventory.json'))]
 assert len(files)==21
 rows=[]
 for f in files:
  for x in json.loads(f.read_text('utf-8-sig'))['entries']:
   if len(x['runs'])<2:continue
   r=x['runs']
   assert sum(n for p,n in r)==x['size']
   end=sum(r[-1]);row=dict(file=f.stem,p=r[0][0],end=end,sha=x['sha256'])
   for unit in [512,4096]:
    start=(end-1)//unit*unit
    lost=sum(max(0,min(p+n,start+unit)-max(p,start))for p,n in r)
    # All physical fragments start on at least a sector boundary in this campaign.
    if r[-1][0]<start:start_in_tail=start-r[-1][0]
    else:start_in_tail=0
    consecutive=r[-1][1]-start_in_tail
    assert 1<=consecutive<=lost
    # A complete CRC and an intact compressed stream, with any missing ISIZE byte.
    only_size=consecutive<=4 and lost==consecutive
    row[str(unit)]=dict(last_chunk=consecutive,lost=lost,only_size=only_size,exactly_size=only_size and lost==4,footer_only=consecutive<=8 and lost==consecutive)
   rows.append(row)
 summary={}
 for u in ['512','4096']:
  summary[u]={k:sum(x[u][k]for x in rows)for k in ['only_size','exactly_size','footer_only']}
  summary[u]['compressed_affected']=len(rows)-summary[u]['footer_only']
 return dict(n=len(rows),summary=summary,rows=rows)
if __name__=='__main__':
 if not __debug__:raise SystemExit('Run without -O')
 q=grade()
 print(q['n'],q['summary'])
 if len(sys.argv)>1:
  with open(sys.argv[1],'x',encoding='utf-8')as out:json.dump(q,out,separators=(',',':'),ensure_ascii=False)