from recover import *
import random,statistics as ss,sys,time
def benchmark():
    fixture=read_image(P/'samples/test-arc7.zip.bin')
    report=scan(fixture);require(len(report)==1 and report[0][1] is not None,'input')
    a=report[0][0]['repairs'][0];d=fixture[a['start']:a['stop']]
    args=[a['size'],a['crc'],a['gap'],512,a['phase']]
    data={k:[] for k in ['shared','separate','no_cache','thirds']}
    rng=random.Random(1225)
    for i in range(5):
        order=list(data);rng.shuffle(order)
        for kind in order:
            if kind=='thirds':
                # Intentionally favorable: guess both cuts from equal-size thirds.
                start=time.perf_counter()
                span=len(d)-a['gap']
                width=((len(fixture)-a['gap']+511)//512//3)*512
                left,right=width-a['start'],width*2-a['start'];hits=[]
                for x in range(512,a['gap'],512):
                    trial=d[:left]+d[left+x:right+x]+d[right+a['gap']:]
                    try:validate(trial,a['size'],int(a['crc'],16))
                    except (ValueError,zlib.error):continue
                    hits.append([left,x,right])
                r=dict(hits=hits,ms=(time.perf_counter()-start)*1000)
            else:
                r=invoke(d,'separated.exe' if kind=='separate' else 'duo.exe',*args,2 if kind=='no_cache' else 1)
            require(r['hits']==a['two']['hits'],kind+' mismatch')
            data[kind].append(r)
    print({k:ss.median(r['ms'] for r in v) for k,v in data.items()})
    Path(sys.argv[1] if len(sys.argv)>1 else 'my_duo.json').write_text(json.dumps(data,indent=1),encoding='utf8')
if __name__=='__main__':benchmark()