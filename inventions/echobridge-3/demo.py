"""One-click lab. The only input to the search is a consecutive CC0 raw image slice."""
import sys,os,hashlib,json,io,zipfile
from pathlib import Path
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import carve,checks
def need(ok):
 if not ok:raise ValueError('复验与记录不一致')
def write(p,b):
 if p.exists():need(p.read_bytes()==b)
 else:
  with p.open('xb') as f:f.write(b)
def main():
 if not __debug__:raise RuntimeError('请关闭 Python 优化模式')
 src=root/'relic128.raw'
 with src.open('rb') as f:need(hashlib.file_digest(f,'sha256').hexdigest()=='74fba201ea04e78f7397025392def39c58cc5bfe6911c3daa83c51b2cd7f7dc2')
 print('读取 RELIC 真实测试盘的 128 MiB 连续区域，不使用文件分配表。',flush=True)
 candidates=[]
 res=carve.go(src,emit=lambda r,b:candidates.append((r,b)))
 truth=json.loads((root/'RELIC'/'all_a.json').read_text('utf8'))['ntfs-fragmented']['results']
 meta=next(r for r in truth if r['file_id']=='89007')
 target=meta['sha256'];ext=meta['extents'];ext[-1][1]-=sum(n for a,n in ext)-meta['size']
 good=[(r,b) for r,b in candidates if hashlib.sha256(b).hexdigest()==target and [[p+1152*1024*1024,n]for p,n in r['runs']]==ext]
 need(len(good)==1);record,data=good[0];need(len(ext)==14)
 with zipfile.ZipFile(io.BytesIO(data))as z:need(z.testzip() is None and len(z.infolist())==6)
 print('14 段的顺序和位置都与发布方记录相符。6 个成员校验通过。')
 print('完整归档 SHA-256：',target)
 t=checks.safety();print('两个歧义反例均识别。256 组窗口比对通过。')
 out=root/'复验结果';out.mkdir(exist_ok=True)
 write(out/'89007-recovered.zip',data)
 write(out/'复验记录.json',json.dumps(dict(sha256=target,physical_bytes=ext,graph=res['graph'],checks=t),indent=1).encode())
 print('复验通过。目录：',out)
if __name__=='__main__':main()