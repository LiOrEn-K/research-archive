from recover import *
import statistics,sys
d=read_image(P/'samples/test-arc7.zip.bin')
v,b=scan(d)[0];r=v['repairs'][0]
rows=[invoke(d[r['start']:r['stop']],'thirds.exe',r['size'],r['crc'],r['gap'],512,r['start'],len(b)) for _ in range(5)]
require(all(i['hits']==r['two']['hits'] for i in rows),'not equal')
print(statistics.median(i['ms'] for i in rows))
with Path(sys.argv[1] if len(sys.argv)>1 else 'my_equal.json').open('x',encoding='utf8') as f:json.dump(rows,f,indent=1)