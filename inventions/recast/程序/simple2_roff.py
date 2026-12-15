"""Post-hoc control: the old manual uses groff size-change escapes."""
from simple2 import *
from fresh import dataset
x,y,m,po=next(r for r in dataset()if r[0]['path']=='/usr/share/man/man8/tcpdump.8.gz')
d=plain(extract(y))
# No old/new word alignment, shift, or insertion address is imported.
d=re.sub(rb'\\s[+-]?[0-9]',b'',d)
from multi import resolve
with (root/x['image']).open('rb',buffering=0)as w:
    md=verify_manifest(w,x,m)
    c,f=13312,14336
    pieces=[physical(w,x['runs'],0,c),physical(w,x['runs'],c+512,f),physical(w,x['runs'],f+512,x['size'])]
    repaired,log=resolve(pieces,[512,512],d,md)
    truth=physical(w,x['runs'],0,x['size'])
    must(hd(truth)==x['sha256'])
    print(json.dumps(dict(log,exact=repaired==truth)))
