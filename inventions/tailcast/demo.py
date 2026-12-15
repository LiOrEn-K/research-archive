"""TailCast Q8 | Python 3.12. Only archive data, never run packages."""
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from q8 import rebuild
from q5 import sha,must
from remote8 import Remote
import argparse,json
def one(old,t,online,save):
    live=Remote(t) if online else None
    def read(l,r):
        b=live.get(l,r) if live else (ROOT/'samples'/t['version']/f'{l}_{r}.bin').read_bytes()
        return b
    try:img,u=rebuild(old,t['size'],t['sha'],read)
    finally:
        if live:live.close()
    must(len(img)==t['size'] and sha(img)==t['sha'],'最终文件与校验值不符')
    route={'tail':'只读尾片','manifest':'转读清单','scan':'时间分段定位','index':'读剩余目录纠正','directory':'常规目录','repair':'校正目录','dense':'整体补足'}[u['route']]
    print(f"通过  {t['version']:<10}  {route} | {u['req']} 次 | 取 {u['bytes']:,} B / 全包 {len(img):,} B | SHA-256 一致",flush=True)
    if save:
        dest=ROOT/'result';dest.mkdir(exist_ok=True)
        f=dest/(t['sha']+'.whl')
        if f.exists():must(sha(f.read_bytes())==t['sha'],'同名结果已存在且不同，不覆盖')
        else:
            with f.open('xb') as out:out.write(img)
        print('已保存：',f)
    return img,u['bytes'],u['req']
def main():
    pa=argparse.ArgumentParser()
    pa.add_argument('--all',action='store_true')
    pa.add_argument('--online',action='store_true')
    pa.add_argument('--save',action='store_true')
    pa.add_argument('--custom',nargs=4,metavar=('OLD','URL','SIZE','SHA256'))
    x=pa.parse_args()
    if x.custom:
        f,url,size,h=x.custom
        must(Path(f).stat().st_size<=64000000,'旧包过大')
        one(Path(f).read_bytes(),dict(version='custom',url=url,size=int(size),sha=h.lower()),True,True)
        return
    print('联网实取：仅访问 PyPI 文件站。' if x.online else '离线复验：只读起始旧包和当时服务器返回的分片，不访问网络。')
    plan=json.loads((ROOT/'plan.json').read_text('utf8'))
    n=size=traffic=calls=0
    for k,chain in enumerate(plan):
        if k and not x.all:break
        p=chain[0];img=(ROOT/'samples'/p['file']).read_bytes()
        must(len(img)==p['size'] and sha(img)==p['sha'],'起始包校验失败')
        print('起始版本：',p['version'])
        for t in (chain[1:] if x.all else chain[1:3]):
            img,b,c=one(img,t,x.online,x.save)
            n+=1;size+=len(img);traffic+=b;calls+=c
    print(f'通过 {n} 次；{calls} 个区间；新版文件响应体 {traffic:,} B / 整包 {size:,} B。')
    print('不计旧包、地址清单、协议开销和失败重试。未安装或执行任何样本。')
if __name__=='__main__':
    try:main()
    except Exception as e:
        print('校验未完成，已停止：',e)
        sys.exit(1)