"""Decode the published test split or a local directory. Never edit the source."""
import sys,json,zipfile,tempfile,subprocess,hashlib
from pathlib import Path
def sha(b):return hashlib.sha256(b).hexdigest()
def decode(source,dest):
 dest=Path(dest);dest.mkdir(parents=True,exist_ok=True)
 out=[]
 def add(f,name,label):
    d=subprocess.check_output(['ffmpeg','-v','error','-nostdin','-i',str(f),'-map','0:a:0','-ac','2','-ar','48000','-f','s16le','-'])
    if len(d)%4 or len(d)//4<160000:raise ValueError('Recording too short')
    path=dest/(name+'.pcm')
    if path.exists() and sha(path.read_bytes())!=sha(d): raise ValueError('existing PCM differs')
    if not path.exists():path.write_bytes(d)
    out.append(dict(name=name,src=label,src_sha=sha(f.read_bytes()),pcm_sha=sha(d),frames=len(d)//4))
    print(name,len(d)//4,flush=True)
 src=Path(source)
 if src.is_file():
    if sha(src.read_bytes())!='365f66acffc57282e474a4c24b32afec3678258c50b8d45646ac849b0a287df3':raise ValueError('unexpected ZIP')
    with zipfile.ZipFile(src) as z, tempfile.TemporaryDirectory() as folder:
        for i,name in enumerate(n for n in z.namelist() if n.startswith('test/') and n.endswith('.mp4')):
            f=Path(folder)/'track.mp4'; f.write_bytes(z.read(name))
            add(f,'test%03d'%i,name)
 else:
    for f in sorted(src.iterdir()):
        if f.suffix.lower() in ('.mp3','.wav','.flac','.ogg','.opus','.m4a'):
            add(f,f.stem,f.name)
 (dest/'inventory.json').write_text(json.dumps(out,ensure_ascii=False,indent=1),'utf8')
if __name__=='__main__':decode(*sys.argv[1:])
