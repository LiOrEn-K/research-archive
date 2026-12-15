"""Use unchanged study code, passing a list of MP3 files as well."""
from study import *
def main():
    eng=Engine(sys.argv[1]);out=Path(sys.argv[2]);folder=Path(sys.argv[3]);out.mkdir(exist_ok=True,parents=True)
    load_cert(Path(__file__).with_name('pairs.bin'))
    rows=[];stats=[]
    for f in sorted(folder.glob('*.mp3')):
        x,y,size,clips=ff24(f)
        info=dict(file=f.stem,frames=len(x),ff_frames=size,clips=clips,src_sha=sha(x),ff_sha=sha(y))
        events=ranges(x,y)
        for cat,lo,up in [('short',1,3),('exact',4,7),('long',8,len(x))]:
            allruns=[(st,n) for st,n in events if lo<=n<=up]
            valid=[(st,n) for st,n in allruns if st>=4096+max(0,8-n) and st+n+48000<=len(x)]
            info[cat+'_all']=len(allruns);info[cat+'_eligible']=len(valid)
            if valid:
                st,n=valid[0]
                rows.extend(audit(eng,f.stem,cat,x,57345,st,n,y[st:st+n],57345,True))
        stats.append(info)
    write(out/'events.csv',stats)
    if rows:write(out/'click.csv',rows)
if __name__=='__main__':main()
