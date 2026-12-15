"""Fedora 11 Live KDE read-only public installation-media acquisition."""
from ubuntu_fetch import check,record,download,sha,root
import requests,sys,subprocess,json,shutil
from pathlib import Path
tag='Fedora-11-x86_64-Live-KDE'
official='https://archives.fedoraproject.org/pub/archive/fedora/linux/releases/11/Live/x86_64/'
base='https://mirror.math.princeton.edu/pub/fedora-archive/fedora/linux/releases/11/Live/x86_64/'
def get():
 m=root/(tag+'-CHECKSUM')
 if not m.exists():
  r=requests.get(official+m.name,timeout=20);r.raise_for_status();record(m,r.content)
 name=tag+'.iso'
 expected=dict((a[1].lstrip('*'),a[0])for x in m.read_text().splitlines() if len(a:=x.split())==2)[name]
 print(name,expected,flush=True)
 iso=download(base+name,name,expected,max_bytes=750000000)
 print('verified',iso.name,flush=True)
 return iso,expected
if __name__=='__main__':get()