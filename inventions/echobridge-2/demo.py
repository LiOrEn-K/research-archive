"""Offline verification of captured FAT spans, ambiguities and header regressions."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from recover import *
import legacy
def rebuild(v,r,g):
    return {v[:i]+v[i+x:j+x]+v[j+g:] for i,x,j in r['hits']}
def counter():
    letters=(b'ABCDEFGHIJKLMNOPQRSTUVWXYZ'*18)[:448]
    bits='110'+''.join(format(i+48,'08b') for i in letters)+'0000000'
    bits+='0'*(-len(bits)%8)
    raw=bytes(int(bits[p:p+8][::-1],2) for p in range(0,len(bits),8))
    actual=[]
    for a in (64,128,192):
        cand=raw[:a]+raw[a+64:320]+raw[384:]
        actual.append('%08x'%zlib.crc32(zlib.decompress(cand,-15)))
    check=invoke(raw,'seam.exe',320,'45a6f9af',128,64,0,0)
    require(actual==['a3649437','45a6f9af','963c0497'] and check['hits']==[[128,64,256]],'lost branch')
    print('同一指令位置、同一长度的三条路径：',', '.join(actual),'。只有中间路径正确。')
def main():
    print('回声桥二期｜离线复验：不读文件分配表，不安装样本中的软件。',flush=True)
    samples=P/'samples';results={}
    for path in sorted(samples.glob('*.part')):
        img=path.read_bytes()
        old=legacy.scan(img)
        new=scan(img)
        ok=[(r,v) for r,v in new if v is not None]
        require(len(ok)==1,'ambiguous archive')
        r,body=ok[0]
        info=r['repairs'][0]
        results[path.name]=(sha(img),body)
        print('\n'+path.stem+'：旧版候选 '+str(sum(v is not None for _,v in old))+'；二期候选 1')
        print('定位分支：'+{'joined':'跨入下一块的码表区域','seam':'同一压缩块内部'}[info['path']])
        print('命中（切口一，第一段多余长度，切口二）：',info[info['path']]['hits'],flush=True)
    # Independent digests read only after recovery.
    scores=json.loads((P/'demo_scores.json').read_text(encoding='utf8'))
    require(len(results)==len(scores)==3,'count')
    for row in scores:
        h,b=results[row['file']]
        require(h==row['damaged_hash'] and sha(b)==row['exact_hash'] and len(b)==row['bytes'],'digest mismatch')
    print('\n三份文件与独立发布件的 SHA-256 一致。')
    counter()
    rep=invoke((samples/'many.raw').read_bytes(),'seam.exe',50000,'d30a05e7',128,64,8,3)
    require(rep['placements']==305371 and rep['zlib']==1,'repeat')
    print('重复数据：305,371 种等价位置，完整解压 1 次。')
    v=(samples/'collision_032bf0a2.raw').read_bytes()
    hit=invoke(v,'seam.exe',1061,'7a7c1f40',128,64,37,3)
    require(hit['placements']==23 and len(rebuild(v,hit,128))==2,'collision test')
    print('校验碰撞：23 个位置对应 2 种不同内容。此例不导出。')
    r=invoke((samples/'large_fixed.raw').read_bytes(),'fixed.exe',18773,'07392a19',69120,512,137,1)
    require(r['hits']==[[2697,6656,6793]],'fixed case')
    print('经过固定码块、第二处断口在后续码表中的回归用例通过。')
    out=P/'复验结果';out.mkdir(exist_ok=True)
    for name,(_,b) in results.items():
        dest=out/(Path(name).stem+'-recovered.zip')
        if not dest.exists():
            with dest.open('xb') as w:w.write(b)
        require(dest.read_bytes()==b,'existing file differs')
    print('\n复验通过。结果是 ZIP 格式的软件发布包副本，不需安装或运行。')
    print(out)
if __name__=='__main__':main()