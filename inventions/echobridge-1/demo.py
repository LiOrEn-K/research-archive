"""Home verification; validates in memory; never launches or extracts any member."""
from pathlib import Path
import sys
home=Path(__file__).resolve().parent
sys.path.insert(0,str(home))
from recover import *
from bench import call,decode,load
def main():
    print('回声桥｜双断口修复复验（离线）',flush=True)
    fixed={}
    for original in ['arc7.zip.bin','D5.docx.bin','D7.pptx.bin']:
        image=P/'samples'/('test-'+original)
        found=scan(read_image(image))
        require(len(found)==1 and found[0][1] is not None,'failed: '+original)
        v,body=found[0]
        stats=v['repairs'][0]['two']
        fixed[original]=body
        print('\n原件类型：'+original[:-4])
        print('从本地头和目录算出多余字节：',v['repairs'][0]['gap'])
        print('检索范围：'+('动态或存储块支点（受限）' if stats['scope']=='pivot_only' else '完整扇区网格'))
        print('理论组合数：',stats['triples'],'；双断口内核完整解压次数：',stats['zlib'])
        print('命中 [第一切点、首段多余长度、第二切点]：',stats['hits'])
    print('\n核对单断口和公开故障样本……',flush=True)
    predictions={}
    for i in load('inputs.json'):
        d=(P/i['path']).read_bytes()
        require(sha(d)==i['sha'],'input digest mismatch')
        r=call(i,6)
        predictions[i['id']]=decode(i,d,r['hits'])
    answers=load('answers.json')
    require(len(answers)==len(predictions)==34,'incomplete sample set')
    for name,r in answers.items():
        require(predictions[name]==[(r['repaired'],r['decoded'])],name+' failed')
    print('15 个 NIST 单段样本和同一次真实故障中的 19 个成员：全部与对照一致。')
    for name,n,c,g,hit in [('edge',27,'76dc4ef2',1,[43]),('incomplete',116,'24056d26',56,[118]),('bad_cl',196,'fdccba98',84,[198]),('bad_dist',196,'fdccba98',48,[198]),('bad_d31',196,'fdccba98',52,[198]),('collision',104,'00f07ead',1,[6,7,8,9])]:
        d=(P/(name+'.raw')).read_bytes()
        r=invoke(d,'bridge.exe',n,c,g,3)
        require(r['hits']==hit,'regression '+name)
        if name=='collision':
            require(len(decode(dict(size=n,crc=c,gap=g),d,hit))>1,'ambiguity')
    print('异常码表回归通过。CRC 碰撞样本命中 4 个位置、存在不同内容，不导出。')
    for name,n,c,g,h in [('stored_250',33600,'05ebb977',128,[512,64,32000]),('single_block',1343,'11f2e90b',58368,[64,64,192])]:
        d=(P/(name+'.raw')).read_bytes()
        r=invoke(d,'duo.exe',n,c,g,64,0)
        require(r['hits']==[h],'regression '+name)
    print('末块等长与无支点回退测试通过。')
    trusted=load('catalog.json')['originals']
    for name,b in fixed.items():
        require(sha(b)==trusted[name]['sha256'],'reference digest mismatch')
    print('三份整文件均通过 NIST 独立原件的 SHA-256 比对。')
    path=P/'复验结果'
    path.mkdir(exist_ok=True)
    for name,b in fixed.items():
        output=path/name[:-4]
        if output.exists():require(sha(output.read_bytes())==sha(b),'output differs; refusing overwrite')
        else:
            with output.open('xb') as f:f.write(b)
        require(sha(output.read_bytes())==sha(b),'disk readback failed')
        print(output.name,len(b),'字节',sha(b))
    print('\n复验通过。恢复副本位于：',path)
if __name__=='__main__':
    main()