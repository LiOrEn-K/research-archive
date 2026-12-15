"""Negative controls on in-memory copies of real public gzip members; not field samples."""
import io,copy,json,zlib
from check_references import BASE,check,verify_stream
def run():
 checks=0
 for d in json.loads((BASE/'A_reference.json').read_bytes()):
  r=copy.deepcopy(max(d['entries'],key=lambda e:len(e['runs'])))
  with (BASE/d['image']).open('rb')as f:
   data=bytearray()
   for pos,n in r['runs']:
    f.seek(pos);data.extend(f.read(n))
  first=r['runs'][0][1]
  r['runs']=[[0,len(data)]]
  check(verify_stream(io.BytesIO(data),r)==r['gzip_header_bytes'],'positive control')
  for label,at in [('header',0),('after first seam',first),('CRC',len(data)-8),('ISIZE',len(data)-1)]:
   data[at]^=1
   try:verify_stream(io.BytesIO(data),r)
   except (ValueError,zlib.error):checks+=1
   else:raise AssertionError('unexpected acceptance '+label)
   finally:data[at]^=1
  for x in [data[:-1],data+b'\0']:
   r['runs']=[[0,len(x)]]
   try:verify_stream(io.BytesIO(x),r)
   except (ValueError,zlib.error):checks+=1
   else:raise AssertionError('unexpected truncation or trailing-byte acceptance')
  print(d['image'],'positive passed, rejected 6 perturbations')
 check(checks==18,'negative controls')
if __name__=='__main__':run()