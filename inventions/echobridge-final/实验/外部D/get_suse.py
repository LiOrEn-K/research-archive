from get_live import *
def obtain(v):
 tag='openSUSE-'+v+'-KDE'+('4'if v=='11.2'else'')+'-LiveCD-x86_64'
 name=tag+'.iso'
 base='https://ftp.gwdg.de/pub/opensuse/discontinued/distribution/'+v+'/iso/'
 sums={'sha1':{'11.4':'8e54d74326387b82d89a6b74ad3cc715fbf3287e','11.2':'5c141f963c768a9f059d1826334cd9f20d455481','12.2':'df206805f54c2959467a8acbf0621ae97674c9a2'}[v],'md5':{'11.4':'5c51ee8f2a4640d841a432d74b195188','11.2':'4dcae07b517c57df23dce802afedf87e','12.2':'ffc91f02ba2a95c71f79f6d8d0a04c96'}[v]}
 for algo,digest in sums.items():
  p=root/(name+'.'+algo)
  if not p.exists():
   r=requests.get(base+p.name,timeout=20);r.raise_for_status();check(len(r.content)<1024);record(p,r.content)
  check(p.read_text().split()[0]==digest and p.read_text().split()[-1].lstrip('*')==name,'published sum')
 iso=download(base+name,name,sums['sha1'],algo='sha1')
 digest=sha(iso,'sha256');check(sha(iso,'md5')==sums['md5'])
 print(v,tag,digest,flush=True)
 return tag,iso,base,sums,digest
if __name__=='__main__':
 with cf.ThreadPoolExecutor(2)as pool:list(pool.map(obtain,sys.argv[1:]))