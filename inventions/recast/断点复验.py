from pathlib import Path
import sys,json,hashlib,collections
sys.dont_write_bytecode=True
R=Path(__file__).resolve().parent
sys.path.insert(0,str(R/'程序'))
from slope import run,plain,must,contexts,solve
from recast import fix
from bench import hd
r=next(x for x in json.loads((R/'实测/分段反例.json').read_text('utf8')) if x['file'].endswith('/wget.info.gz'))
a=(R/'样本/wget.damaged.gz').read_bytes()
old=(R/'样本/wget.previous.gz').read_bytes()
c=r['cut'];before=a[:c];after=a[c+512:]
must(hd(old)==r['old_sha256'] and a[c:c+512]==bytes(512))
ctx=next(contexts(before,[c]))[1]
d=plain(old)
baseline=fix(before,after,d,ctx)
hits=dict(run(before,after,d))
cross=dict(solve(before,after,d,ctx,collections.Counter(),True))
# The check is independent of the search; the reference came from the intact disk image.
ref=r['expected_sha256']
mat=[z for z in hits if hd(before+z+after)==ref]
must(len(mat)==1 and mat[0]in cross and mat[0]not in baseline)
p=mat[0];h=hits[p];z=cross[p]
must(plain(before+p+after))
print('openSUSE 12.2：两个物理区段，区段间隔',r['runs'][1][0]-sum(r['runs'][0]),'字节。')
print('第二段起始处人为遮去 512 字节；直接按左锚移植未命中。')
print('旧版多出',h['remove'],'字节；定位的切点',h['cut'],'；压缩缺口对应',h['n'],'个解压字节。')
print('若分别固定左、右旧版取值，后文会有',z['track'][0][1],'和',z['track'][1][1],'个字节不同。')
print('两种反演程序都恢复了压缩原件；与遮挡前封存的 SHA-256 相同。')