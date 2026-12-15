"""Two-clock comparator. Archive data only. Python 3.12; no installation."""
from q5 import (Pool,sha,Stop,must,put,u32,key,local,fields,find_record,verified_old,
                directory,sparse,struct,io,zipfile,re,zlib,csv,Counter)
from datetime import datetime,timedelta
def dos(d):
    t=datetime(*d)
    return struct.pack('<HH',t.hour*2048+t.minute*32+t.second//2,(t.year-1980)*512+t.month*32+t.day)
def calendar(h):
    a,b=struct.unpack_from('<HH',h,12)
    return datetime(1980+b//512,b//32%16,b%32,a//2048,a//32%64,2*(a%32))
def candidates(d,source,target):
    yield d
    a=d.replace(source,target)
    if a!=d:yield a
    # A version step can be shared by another pinned dependency, but need not be.
    step=int(target.split(b'.')[-1])-int(source.split(b'.')[-1])
    if step and len(a)<300000:
        for j,m in enumerate(re.finditer(rb'==\s*\d{1,6}\.\d{1,6}\.(\d{1,6})\b',a)):
            if j>=24:break
            m2=int(m[1])+step
            if m2>=0:yield a[:m.start(1)]+str(m2).encode()+a[m.end(1):]
def deflate(raw,method=8):
    return zlib.compress(raw,6,wbits=-15) if method==8 else raw
def attempt(data,old,pool,target,S,policy):
    n=pool.n;di=old[2]
    tail=pool.get(n-min(n,max(256,min(4096,di+128))),n,'尾部')
    N,c,w=find_record(tail)
    must(c+w+22==n and find_record(data)[0]==N,'成员数变化')
    last=tail.rfind(b'PK\x01\x02',0,len(tail)-22)
    must(last>=0,'尾片不足')
    h,k=fields(tail,last);recordname=tail[last+46:-22]
    must(len(recordname)==k and recordname.endswith(b'.dist-info/RECORD'),'末条记录')
    oldc=find_record(data)[1]
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        files=z.infolist();names=[i.filename.encode() for i in files]
        src=names[-1].split(b'.dist-info/')[0];dst=recordname.split(b'.dist-info/')[0]
        project,ver=src.rsplit(b'-',1);dest,ver2=dst.rsplit(b'-',1)
        must(project==dest and all(re.fullmatch(rb'\d{1,6}(\.\d{1,6}){1,4}',v)for v in (ver,ver2)),'非常规版本')
        nn=[dst+x[len(src):] if x.startswith((src+b'.data/',src+b'.dist-info/')) else x for x in names]
        must(sum(46+len(x) for x in nn)==w,'目录长度变化')
        first=next(i for i,x in enumerate(nn) if x.startswith((dst+b'.data/',dst+b'.dist-info/')))
        must(first>=2 and first<N-1,'尾部布局')
        # Match old and new physical suffix CEN headers by their version-normalised paths.
        headers={};pos=len(tail)-22-sum(46+len(name) for name in nn[first:])
        must(pos>=0,'尾片没有覆盖锚点')
        for i in range(first,N):
            hh,t=fields(tail,pos)
            must(tail[pos+46:pos+46+t]==nn[i],'锚点异序')
            headers[i]=hh;pos+=46+t
        clocks=Counter(i.date_time for i in files[:first])
        oldclock,num=clocks.most_common(1)[0];must(num>=.50*first,'主体时间分散')
        # The earliest actual suffix clock is a cheap initial guess, not a fact.
        lastclock=calendar(headers[N-1])
        main=dos(min(map(calendar,headers.values())).timetuple()[:6])
        if policy=='no_transfer':main=dos(lastclock.timetuple()[:6])
        S.update(bulk_count=num)
        oldhead=[];index=oldc
        for x in names:
            hh,t=fields(data,index);must(data[index+46:index+46+t]==x,'旧索引不适配')
            oldhead.append(hh);index+=46+t
        # Only one presumed version emitter outside the suffix. No private build recipe.
        code=z.read(files[0]);must(ver in code and len(code)<=300000 and files[0].date_time!=oldclock,'首成员非版本载体')
        new0=code.replace(ver,ver2);body0=deflate(new0,files[0].compress_type)
        members={}
        for j,hh in headers.items():
            if j==N-1:continue
            raw=z.read(files[j])
            must(len(raw)<2000000,'尾部成员上限')
            for count,b in enumerate(candidates(raw,ver,ver2)):
                if policy=='literal' and count>=2:break
                if len(b)!=u32(hh,24) or zlib.crc32(b)!=u32(hh,16):continue
                pay=deflate(b,hh[10])
                if len(pay)==u32(hh,20):
                    members[j]=(b,pay);break
            must(j in members,'版本候选不符合尾部指纹')
        # Reconstitute the inner manifest without downloading it. CRC is a rejection
        # filter, not the integrity check. The outer digest is always compulsory.
        tab=list(csv.reader(io.StringIO(z.read(files[-1]).decode('utf-8'))))
        must(len(tab)==N and all(len(t)==3 for t in tab),'清单布局')
        out=io.StringIO(newline='');wr=csv.writer(out,lineterminator='\n')
        for j,name in enumerate(nn):
            if j==N-1:row=['','']
            elif j==0 or j in members:
                b=new0 if j==0 else members[j][0];row=[key(b),len(b)]
            else:row=tab[j][1:]
            wr.writerow([name.decode(),*row])
        manifest=out.getvalue().encode()
        must(len(manifest)==u32(h,24) and zlib.crc32(manifest)==u32(h,16),'清单残差非零')
        encoded=deflate(manifest,h[10])
        must(len(encoded)==u32(h,20),'清单编码长度')
        members[N-1]=(manifest,encoded)
        blob=[];cen=[];offset=0
        for j,name in enumerate(nn):
            if j in headers:
                head=headers[j];body=members[j][1]
                must(offset==u32(head,42),'尾部跨度不匹配')
            else:
                oldh=oldhead[j]
                head=oldh[:12]+main+oldh[16:42]+put(offset)
                if j==0:
                    head=head[:16]+struct.pack('<III',zlib.crc32(new0),len(body0),len(new0))+head[28:]
                    body=body0
                else:
                    base=files[j].header_offset+30+len(name)
                    body=data[base:base+files[j].compress_size]
            segment=local(head,name)+body
            blob.append(segment);cen.append(head+name);offset+=len(segment)
        must(offset==c,'主体跨度不匹配')
        candidate=bytearray(b''.join(blob+cen+[tail[-22:]]))
        must(len(candidate)==n,'合成长度错误')
        # Comparison only. Query the first two CEN clocks after the same
        # content checks instead of trying the suffix-based prediction.
        extra=pool.get(c+12,c+46+len(nn[0])+16,'首二时标')
        firststamp,regular=extra[:4],extra[-4:]
        off=c
        for i in range(first):
            stamp=firststamp if not i else regular
            addr=u32(candidate,off+42)
            candidate[addr+10:addr+14]=candidate[off+12:off+16]=stamp
            off+=46+len(nn[i])
        if sha(candidate)==target:return bytes(candidate)
        # Keep the same suffix hypothesis for the subsequent split search.
        off=c
        for i in range(first):
            addr=u32(candidate,off+42)
            candidate[addr+10:addr+14]=candidate[off+12:off+16]=main
            off+=46+len(nn[i])
        trial=1
        S['trials']=trial
        must(policy=='auto' and 130<first<20000 and n<=8000000 and pool.cap>=9,'时间假设不符')
        # A manifest match cannot authenticate the two copies of each ZIP timestamp.
        # If a build straddled a DOS tick, bracket its run transition with tiny
        # samples; enumerate remaining cuts by patching BOTH copies in lockstep.
        start=[c]
        for name in nn:start.append(start[-1]+46+len(name))
        def real_directory():
            # Use one last request for unmodelled clocks. At most 5 short
            # probes can overlap here. All repeated bytes are charged.
            htail=n-len(tail)
            mid=pool.get(start[64],htail,'非单转换，读取目录余部')
            idx=prefix+mid+tail
            for j in range(N):
                hh,m=fields(idx,start[j]-c)
                must(m==len(nn[j]) and u32(hh,42)==u32(candidate,start[j]+42),'目录位置变化')
                p=u32(hh,42)
                candidate[p+10:p+14]=hh[12:16]
            candidate[c:]=idx
            must(sha(candidate)==target,'目录校正失败')
            S.update(index_repair=True)
            return bytes(candidate)
        prefix=pool.get(c,start[64],'目录首窗')
        def apply(i,clock):
            p=u32(candidate,start[i]+42)
            candidate[p+10:p+14]=candidate[start[i]+12:start[i]+16]=clock
        for i in range(64):
            h,m=fields(prefix,start[i]-c)
            must(h[:12]+h[16:]==candidate[start[i]:start[i]+12]+candidate[start[i]+16:start[i]+46],'预测与首窗有非时间差异')
            apply(i,h[12:16])
        if sha(candidate)==target:
            S.update(scan=1);return bytes(candidate)
        pre=prefix[start[63]-c+12:start[63]-c+16]
        if pre==main:return real_directory()
        lo=64;hi=first
        # All cuts in [lo,hi] remain possible. A non-monotonic trace can fail;
        # no candidate bypasses the independent release digest.
        while hi-lo>200 and len(pool.log)<pool.cap-1:
            mid=(lo+hi)//2;where=start[mid]+12
            witness=pool.get(where,where+4,'时标探针')
            if witness not in (pre,main):return real_directory()
            if witness==pre:lo=mid+1
            else:hi=mid
        if hi-lo>200:return real_directory()
        for i in range(64,lo):apply(i,pre)
        for j in range(lo,hi+1):
            if j>lo:apply(j-1,pre)
            if sha(candidate)==target:
                S.update(scan=j-lo+1,cut=j,window=[lo,hi]);return bytes(candidate)
        return real_directory()
def rebuild(data,n,target,reader,policy='auto',cap=10):
    must(4<=cap<=10 and 0<n<=64000000 and re.fullmatch('[0-9a-f]{64}',target),'目标参数')
    def checked(l,r):
        try:
            body=reader(l,r)
            if not isinstance(body,bytes) or len(body)!=r-l:raise OSError('分片长度异常')
            return body
        except Exception as error:raise OSError('未获得有效分片，已停止') from error
    pool=Pool(n,checked,cap);old=verified_old(data);s={};result=None
    can=old[1]==1 and old[3] and find_record(data)[2]>=4096
    if old[3] and find_record(data)[2]>=4096 and policy!='baseline' and old[6]:
        try:
            result=attempt(data,old,pool,target,s,policy)
            s['route']='index' if s.get('index_repair') else 'scan' if 'scan' in s else 'tail'
        except (Stop,ValueError,OverflowError,struct.error,zlib.error,csv.Error,UnicodeError) as e:
            s['why']=str(e)
    if result is None:
        if len(pool.log)>1:
            raise Stop('时标校正失败，停止并保留原文件')
        if can:
            result=sparse(pool,old,s,'forecast',target)
            s['route']='dense' if 'skip' in s else 'manifest'
        else:
            result=directory(pool,old,s);s['route']='directory'
    if s['route']=='manifest' and sha(result)!=target and len(pool.log)<cap:
        from q5 import obtain_cen
        _,c,_=find_record(result)
        idx=obtain_cen(pool,c)
        tmp=bytearray(result[:c]+idx);i=c
        while i<n-22:
            h,m=fields(tmp,i);p=u32(h,42)
            must(p+30<=c and tmp[p:p+4]==b'PK\x03\x04','索引失配')
            tmp[p+10:p+14]=h[12:16];i+=46+m
        result=bytes(tmp);s['route']='repair'
    must(len(result)==n and sha(result)==target,'拒绝保存：完整文件 SHA-256 或长度错误')
    s.update(bytes=pool.bytes,req=len(pool.log),log=pool.log)
    return result,s
