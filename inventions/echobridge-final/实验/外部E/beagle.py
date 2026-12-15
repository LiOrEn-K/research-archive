"""Read-only ARM SD partition stream from BeagleBoard.org, with the published hash."""
import lzma,struct,sys
from fetch_e import root,check,download,record,sha,store,requests
def run(key='deb'):
 check(key in ('deb','ang'))
 if key=='deb':
  tag='bone-debian-7.5-2014-05-14-2gb';expect=(198656,3282944)
  page='debian-7-5-beaglebone-beaglebone-black-2gb-sd-2014-05-14'
  digest='22b494a2de31fcbe21aa9d08b6143eb95ac464c6106c71d6d2b1735abb4872a1'
 else:
  tag='BBB-eMMC-flasher-2013.09.04';expect=(144585,6988275)
  page='angstrom-distribution-beaglebone-black-2gb-emmc-2013-09-04'
  digest='a38e67bd2129baadb45959b35f42d4f35a889fd5ce6fd81df8f2333566f53472'
 file=tag+'.img.xz'
 source='https://files.beagle.cc/file/beagleboard-public-2021/images/'+file
 doc='https://www.beagleboard.org/distros/'+page
 man=source+'.sha256sum'; s=digest
 ref=root/(tag+'.sums')
 if not ref.exists():
  with requests.get(man,timeout=25)as r:
   r.raise_for_status();check(0<len(r.content)<4096)
   record(ref,r.content)
 check(ref.read_text('ascii').split()==[s,file],'published checksum')
 p=download(source,file,s,540000000)
 dst=root/(tag+'.img');tmp=dst.with_suffix('.img.new')
 with lzma.open(p)as f:
  head=f.read(512)
  check(head[510:512]==b'\x55\xaa' and head[466]==131,'MBR partition')
  base,blocks=struct.unpack_from('<II',head,470);check((base,blocks)==expect)
  start=base*512;end=(base+blocks)*512;pos=512
  with tmp.open('wb')as g:
   while b:=f.read(2**20):
    if pos<end and pos+len(b)>start:g.write(b[max(0,start-pos):end-pos])
    pos+=len(b);check(pos<=4300000000,'expansion cap')
  check(pos>=end and tmp.stat().st_size==end-start,'raw length')
 digest=sha(tmp,'sha256')
 if dst.exists():check(sha(dst,'sha256')==digest);tmp.unlink()
 else:tmp.replace(dst)
 meta=dict(image=dst.name,image_sha256=digest,size=dst.stat().st_size,source=source,official=doc,archive_sha256=s,archive_bytes=p.stat().st_size,archive_manifest=man,disk_bytes=pos,start_byte=start)
 store(tag,meta);print(meta,flush=True)
if __name__=='__main__':run(*sys.argv[1:])