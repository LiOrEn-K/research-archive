"""桥取 Q5. Python 3.12. Reads bytes only; never imports a wheel.
Offsets are half-open in this module. No pre-built index on the source server.
"""
import hashlib,base64,zipfile,struct,io,csv,zlib,re,itertools
from collections import Counter
from pathlib import Path
sha=lambda b:hashlib.sha256(b).hexdigest()
class Stop(Exception): pass
def must(ok,why):
    if not ok:raise Stop(why)
def u32(d,i=0):return struct.unpack_from('<I',d,i)[0]
def put(x):return struct.pack('<I',x)
def key(d):return 'sha256='+base64.urlsafe_b64encode(hashlib.sha256(d).digest()).rstrip(b'=').decode()
def find_record(d):
    if len(d)<22 or d[-22:-18]!=b'PK\x05\x06':raise Stop('非无注释单盘 ZIP')
    _,a,b,m,n,w,c,h=struct.unpack('<4s4H2IH',d[-22:])
    must(a==b==h==0 and n==m and 1<n<=20000,'目录类型')
    return n,c,w
def local(c,name):return b'PK\x03\x04'+c[6:30]+b'\x00\x00'+name
def fields(data,offset=0):
    h=data[offset:offset+46]
    must(len(h)==46 and h[:4]==b'PK\x01\x02','中央目录格式')
    n,a,b,m=struct.unpack_from('<4H',h,28)
    must(a==b==m==0 and 0<n<=4096,'非常规目录')
    must(struct.unpack_from('<H',h,8)[0] in (0,2048) and struct.unpack_from('<H',h,10)[0] in (0,8),'编码不支持')
    return h,n
def verified_old(data):
    n,c,w=find_record(data)
    must(c+w+22==len(data) and len(data)<=64000000,'旧包大小')
    ratios={};blockmap={};styles=[];di=0;attrs={}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        members=z.infolist()
        must(len(members)==n and sum(i.file_size for i in members)<=192000000,'旧包解压上限')
        suffix=members[-1].filename
        must(suffix.endswith('.dist-info/RECORD'),'旧包缺少尾清单')
        special=False;final_order=True
        for i in members:
            o=i.header_offset
            must(not i.flag_bits&9 and i.compress_type in (0,8) and i.file_size<=32000000,'旧成员类型')
            ratios[i.filename.encode()]=i.compress_size/max(1,i.file_size)
            d=z.read(i)
            a,b=struct.unpack_from('<HH',data,o+26)
            t=o+30+a+b
            body=data[t:t+i.compress_size]
            must(len(body)==i.compress_size,'旧包损坏')
            blockmap[(key(d),len(d))]=(i.compress_type,i.CRC,body)
            if i.filename.startswith((suffix[:-6],suffix[:-len('.dist-info/RECORD')]+'.data/')):di+=46+len(i.filename.encode());special=True
            else:
                if special: final_order=False
                styles.append((i.date_time,i.compress_type,i.flag_bits))
                attrs[i.filename.encode()]=i.external_attr
        rec=z.read(members[-1]).decode('utf8')
        rows=list(csv.reader(io.StringIO(rec)))
        ok=final_order and [r[0] for r in rows if r]==[i.filename for i in members]
    must(styles and attrs,'无常规成员')
    profile,num=Counter(styles).most_common(1)[0]
    sample2=0 if styles[0]==profile else 46+len(members[0].filename.encode())
    eligible=(num>=.99*len(styles) and (not sample2 or styles[1]==profile))
    return blockmap,1 if eligible else 2,di,ok,attrs,Counter(attrs.values()).most_common(1)[0][0],sample2,ratios,sum(i.compress_size for i in members)/max(1,sum(i.file_size for i in members))

class Pool:
    def __init__(self,n,reader,cap=10):
        self.n=n;self.reader=reader;self.log=[];self.cap=cap;self.have=[];self.steps=[]
    def get(self,l,r,why):
        must(0<=l<=r<=self.n,'越界')
        if l==r:return b''
        for i,j,d in self.have:
            if i<=l and r<=j:return d[l-i:r-i]
        must(len(self.log)<self.cap,'超出请求预算')
        d=self.reader(l,r)
        must(isinstance(d,bytes) and len(d)==r-l,'响应长度不对')
        self.log.append([l,r,why,sha(d)]);self.have.append((l,r,d))
        return d
    def holes(self):
        p=0;todo=[]
        for l,r,_ in sorted(self.have):
            if p<l:todo.append((p,l))
            p=max(p,r)
        if p<self.n:todo.append((p,self.n))
        return todo
    @property
    def bytes(self):return sum(r-l for l,r,*_ in self.log)

def sparse(pool,old,stats,side='forecast',digest=None):
    n=pool.n;blocks,styles,di,ordered,attrs,dominant,sample2,ratios,avg=old
    must(styles==1 and ordered,'旧包非统一布局')
    tail_n=min(n,max(256,min(4096,di+128)))
    end=pool.get(n-tail_n,n,'尾部')
    count,c,cs=find_record(end)
    must(c+cs+22==n and cs>tail_n+100 and c>0,'目录太短或字段异常')
    last=end.rfind(b'PK\x01\x02',0,len(end)-22)
    must(last>=0,'末条不可见')
    h,sz=fields(end,last);rn=end[last+46:-22]
    must(len(rn)==sz and rn.endswith(b'.dist-info/RECORD') and u32(h,24)<=8000000,'清单定位')
    pos=u32(h,42)
    must(pos+30+sz+u32(h,20)==c,'清单地址不闭合')
    sample=46+sample2
    must(c+sample<n-tail_n,'样本范围')
    recview=pool.get(pos,c+sample,'成员清单与目录首样本')
    rec,base=recview[:-sample],recview[-46:]
    head0=recview[-sample:][:46]
    fields(head0);fields(base)
    must(local(h,rn)==rec[:30+len(rn)] and u32(h,24)<=max(65536,cs*12),'清单头')
    raw=rec[30+len(rn):]
    if h[10]==8:
        z=zlib.decompressobj(-15)
        raw=z.decompress(raw,u32(h,24)+1)
        must(z.eof and not z.unused_data,'清单压缩流')
    must(len(raw)==u32(h,24) and zlib.crc32(raw)==u32(h,16),'清单校验')
    rows=list(csv.reader(io.StringIO(raw.decode('utf8'))))
    must(len(rows)==count and all(len(r)==3 for r in rows),'清单数量')
    names=[r[0].encode() for r in rows]
    must(names[-1]==rn and len(set(names))==count and all(0<len(t)<4097 for t in names),'清单次序')
    starts=[c]
    for name in names:starts.append(starts[-1]+46+len(name))
    must(starts[-1]==n-22,'有扩展或注释')
    pfx=(rn[:-6],rn[:-len(b'.dist-info/RECORD')]+b'.data/')
    if sample2:must(46+len(names[0])==sample2 and recview[-sample+46:-46]==names[0],'首样本错位')
    first=next(i for i,k in enumerate(names) if k.startswith(pfx))
    must(0<first<count and all(k.startswith(pfx) for k in names[first:]),'非尾部元数据')
    if starts[first]<n-tail_n:
        end=pool.get(starts[first],n-tail_n,'补齐尾部属性')+end
    tail_n=len(end)
    virt=[None]*count;ln=[0]*count
    def meta(i):
        o=starts[i]-(n-tail_n)
        head,m=fields(end,o)
        must(end[o+46:o+46+m]==names[i],'目录与清单异序')
        return head
    def template(i):
        header=head0 if i==0 else base
        return header[:38]+put(attrs.get(names[i],dominant))+header[42:]
    for j in range(first,count):meta(j)
    cumul=0
    for j,(_,dig,sz) in enumerate(rows[:-1]):
        if not sz.isdigit() or (dig,int(sz)) not in blocks:continue
        method,crc,body=blocks[(dig,int(sz))]
        name=names[j]
        if j<first:
            ref=template(j)
            h=ref[:16]+struct.pack('<IIIH',crc,len(body),int(sz),len(name))+ref[30:42]+put(0)
        else:h=meta(j)
        if (method,crc,len(body),int(sz))!=(h[10],u32(h,16),u32(h,20),u32(h,24)):continue
        cumul+=30+len(name)+len(body)
        must(cumul<=pos,'预计复制超限')
        virt[j]=local(h,name)+body;ln[j]=len(virt[j])
    # The suffix and prefix are anchored physically. Every interior known run
    # has multiple possible offset witnesses, including the first following header.
    unknown=[i for i in range(count-1) if virt[i] is None]
    stats.update(total=count,miss=len(unknown),cen=cs+22,record=len(rec))
    pref=[0]
    for v in ln:pref.append(pref[-1]+v)
    mandatory=pos-pref[count-1]
    must(mandatory>=0 and (unknown or not mandatory),'压缩长度矛盾')
    if mandatory>0.85*n or len(unknown)>1500:
        stats.update(skip='高差异或规划规模超限')
        must(len(pool.log)+len(pool.holes())<=pool.cap,'请求超限')
        for a,b in pool.holes():pool.get(a,b,'高差异补足')
        return b''.join(d for a,b,d in sorted(pool.have))
    physical={0:head0[12:16]}
    if unknown:
        # Each unseen equivalence class represents one unknown compressed length.
        # Disjoint copies can be skipped *before* their physical offsets are known.
        H={i:30+len(names[i]) for i in unknown}
        keyid={i:tuple(rows[i][1:]) if i<first and rows[i][1].startswith('sha256=') and side not in ('plain','plain25') else (i,) for i in unknown}
        must(all(rows[i][2].isdigit() and int(rows[i][2])<=32000000 for i in unknown),'缺少成员长度')
        fixed={i:u32(meta(i),20) for i in unknown if i>=first}
        observed={};pred={}
        for i in unknown:
            raw=int(rows[i][2])
            size=raw*ratios.get(names[i],avg)
            margin=(size*.1+8 if side in ('plain','react','forecast10') else size*.025+36 if size>=1000 else size*.1+8)
            pred[i]=max(2,round(size+margin))
        gap={i:pref[j]-pref[i+1] for i,j in zip(unknown,unknown[1:])}
        gap[unknown[-1]]=0
        at=pref[unknown[0]]
        stoppos=pos-(pref[count-1]-pref[unknown[-1]+1])
        top=0;out=bytearray(pos);saved=0;cloned=[];exact=0;decisions=[]
        for k,i in enumerate(unknown):
            a=keyid[i]
            if a in observed:
                ref=template(i);body,crc=observed[a]
                h=ref[:16]+struct.pack('<IIIH',crc,len(body),int(rows[i][2]),len(names[i]))+ref[30:42]+put(0)
                must(at+H[i]+len(body)<=stoppos,'复用越界')
                blob=local(h,names[i])+body
                if top>at:
                    part=bytes(out[at:min(top,at+len(blob))])
                    must(part[:10]==blob[:len(part)][:10] and part[14:]==blob[:len(part)][14:],'同摘要成员编码不一致')
                    if len(part)>=14:
                        physical[i]=part[10:14]
                        blob=blob[:10]+part[10:14]+blob[14:]
                virt[i]=blob;at+=len(blob)+gap[i];cloned.append(i);saved+=len(body)
                continue
            while True:
                if top>=at+30:
                    must(out[at:at+4]==b'PK\x03\x04' and out[at+26:at+30]==struct.pack('<HH',len(names[i]),0),'成员头错位')
                    fixed[i]=u32(out,at+18)
                if i in fixed and top>=at+H[i]+fixed[i]:
                    b=at+H[i]+fixed[i]
                    must(out[at:at+4]==b'PK\x03\x04' and out[at+30:at+H[i]]==names[i] and u32(out,at+18)==fixed[i],'实读成员不符')
                    blob=bytes(out[at:b]);virt[i]=blob
                    if i<first:physical[i]=blob[10:14]
                    if len(a)==2:
                        payload=blob[H[i]:]
                        must(blob[8:10]==template(i)[10:12],'压缩方法改变')
                        d=raw_value(payload,blob[8],int(rows[i][2]))
                        must(key(d)==a[0] and len(d)==int(a[1]) and zlib.crc32(d)==u32(blob,14),'代表体摘要异常')
                        observed[a]=(payload,u32(blob,14))
                    at=b+gap[i]
                    break
                remain=pool.cap-len(pool.log)
                must(remain>0,'请求次数用尽')
                future=unknown[k:];unit={u:len(d[0]) for u,d in observed.items()}
                for j in future:
                    if j in fixed:unit[keyid[j]]=fixed[j]
                totals=Counter();room=stoppos-at;seen=set(observed);rep=[];skips={};last=None
                for j in future:
                    u=keyid[j]
                    room-=H[j]+gap[j]
                    if u in unit:room-=unit[u]
                    else:totals[u]+=1
                    if u not in seen:
                        rep.append(j);last=j;skips[j]=gap[j]
                        if side not in ('plain','plain25','react','react25'):seen.add(u)
                    else:
                        skips[last]+=H[j]+unit.get(u,pred[j])+gap[j]
                must(room>=0,'负剩余量')
                keep=sorted((j for j in rep[:-1] if skips[j]>0),key=lambda j:-skips[j])[:remain-1]
                stop=min(keep) if keep else rep[-1]
                if remain==1 and side in ('react','react25'):stop=future[-1]
                coeff=Counter();size=0
                for j in future:
                    u=keyid[j];size+=H[j]
                    if u in unit:size+=unit[u]
                    else:coeff[u]+=1
                    if j==stop:break
                    size+=gap[j]
                # The desired prefix is exact when its unknown-count vector
                # is proportional to the residual vector. No ratio estimate then.
                if not coeff:mode='known'
                else:
                    ref=next(iter(coeff));x=coeff[ref];y=totals[ref]
                    if all(coeff[u]*y==m*x for u,m in totals.items()) and (room*x)%y==0:
                        size+=room*x//y;mode='residual';exact+=1
                    else:
                        size+=sum(pred[j] for j in future if j<=stop and keyid[j] not in unit)
                        mode='predict'
                lo=max(at,top);hi=min(stoppos,max(lo+1,at+30,at+size))
                must(lo<hi<=stoppos,'预测越界')
                decisions.append([i,stop,mode,len(rep),len(future),lo,hi])
                out[lo:hi]=pool.get(lo,hi,'代表段·'+mode);top=hi
        must(at==stoppos,'代表段长度未闭合')
        stats.update(replicas=len(cloned),cloned=cloned,replica_body=saved,exact=exact,decisions=decisions)
    virt[-1]=rec
    cen=[];off=0
    for j,(blob,name) in enumerate(zip(virt,names)):
        h=template(j) if j<first else meta(j)
        cen.append(h[:6]+blob[4:30]+h[32:42]+put(off)+name);off+=len(blob)
    must(off==c,'长度不闭合')
    result=b''.join(virt+cen+[end[-22:]])
    must(len(result)==n,'包大小不符')
    # Repair only from physically sampled local headers. A class representative
    # transfers the coded body, never authority for another directory's clock.
    if digest and sha(result)!=digest and len(set(physical.values()))>1:
        bypath={}
        for i,clock in physical.items():
            for level in range(1,min(12,names[i].count(b'/'))+1):
                path=tuple(names[i].split(b'/')[:level])
                bypath.setdefault(path,set()).add(clock)
        changed=0
        for j in range(first):
            if j in physical:continue
            folders=names[j].split(b'/')[:-1][:12]
            while folders:
                candidates=bypath.get(tuple(folders),set())
                if len(candidates)==1:
                    t=next(iter(candidates))
                    if virt[j][10:14]!=t:
                        virt[j]=virt[j][:10]+t+virt[j][14:]
                        cen[j]=cen[j][:12]+t+cen[j][16:]
                        changed+=1
                    break
                folders.pop()
        if changed:
            trial=b''.join(virt+cen+[end[-22:]])
            if sha(trial)==digest:
                stats['path_clock']=changed
                return trial
    return result
def raw_value(data,method,limit):
    if method==0:return data
    must(0<=limit<=32000000,'单成员太大')
    z=zlib.decompressobj(-15)
    r=z.decompress(data,limit+1)
    must(len(r)==limit and z.eof and not z.unused_data,'压缩成员')
    return r

def obtain_cen(pool,c):
    start=c
    parts=[]
    for i,j,d in sorted(pool.have):
        if j<=start:continue
        if i>start:parts.append(pool.get(start,i,'目录补段'));start=i
        parts.append(d[start-i:]);start=j
    if start<pool.n:parts.append(pool.get(start,pool.n,'目录补段'))
    return b''.join(parts)

def directory(pool,old,stats):
    # Conventional full directory route. Regenerate even the RECORD body when possible.
    n=pool.n
    end=pool.get(n-22,n,'尾定位')
    count,c,cs=find_record(end);must(c+cs+22==n,'目录范围')
    data=obtain_cen(pool,c)
    dic={(m,crc,length,len(payload)):payload for (_,length),(m,crc,payload) in old[0].items()}
    entries=[];u=0;pos=0;missing=[];exp=0
    for j in range(count):
        h,k=fields(data,u);name=data[u+46:u+46+k];u+=46+k
        must(u32(h,42)==pos and len(name)==k,'布局异常')
        p=local(h,name)
        m=h[10];cl=u32(h,20);ul=u32(h,24);exp+=ul
        must(exp<=192000000 and cl<=n and ul<=32000000,'目录限额')
        body=dic.get((m,u32(h,16),ul,cl))
        start=pos+len(p)
        if body is None and j<count-1 and cl:missing.append((start,start+cl))
        pos=start+cl
        entries.append((name,h,start,cl,p,body))
    must(entries[-1][0].endswith(b'.dist-info/RECORD') and pos==c and u==cs,'清单位置')
    budget=pool.cap-len(pool.log)-1  # reserve for a noncanonical RECORD
    if missing:
        must(budget>0,'预算')
        splits=set(j for _,j in sorted(((b-a,i) for i,((_,a),(b,_)) in enumerate(zip(missing,missing[1:]))),reverse=True)[:budget-1])
        begin=missing[0][0]
        for i,(_,b) in enumerate(missing):
            if i in splits or i==len(missing)-1:
                pool.get(begin,b,'目录法差异')
                if i+1<len(missing):begin=missing[i+1][0]
    w=io.StringIO(newline='');writer=csv.writer(w,lineterminator='\n');parts=[]
    for name,h,start,cl,p,d in entries[:-1]:
        if d is None:d=pool.get(start,start+cl,'成员')
        raw=raw_value(d,h[10],u32(h,24))
        writer.writerow([name.decode(),key(raw),str(len(raw))]);parts.extend((p,d))
    name,h,start,cl,p,d=entries[-1];writer.writerow([name.decode(),'',''])
    stats.update(total=count,miss=len(missing),cen=cs+22,record=len(p)+cl)
    if d is None:
        for sep in ('\n','\r\n'):
            raw=w.getvalue().replace('\n',sep).encode()
            if len(raw)!=u32(h,24) or zlib.crc32(raw)!=u32(h,16):continue
            for level in (6,9,1):
                d=raw if h[10]==0 else zlib.compress(raw,level,wbits=-15)
                if len(d)==cl:break
                d=None
            if d is not None:break
        if d is None:
            d=pool.get(start,start+cl,'原清单')
    return b''.join(parts+[p,d,data])

def restore(old_data,n,target_sha,reader,cap=10,side='forecast',mode='auto'):
    must(4<=cap<=64 and 0<n<=64000000 and re.fullmatch('[0-9a-f]{64}',target_sha),'无效目标摘要')
    pool=Pool(n,reader,cap);stats={}
    try:
        old=verified_old(old_data)
        select=mode=='sparse' or mode=='auto' and old[1]==1 and old[3] and find_record(old_data)[2]>=4096
        if select:
            data=sparse(pool,old,stats,side,target_sha)
            stats['route']='dense' if 'skip' in stats else 'class'
        else:
            data=directory(pool,old,stats)
            stats['route']='direct'
        if select and sha(data)!=target_sha:
            c=find_record(data)[1]
            data=data[:c]+obtain_cen(pool,c)
            stats['route']='repair'
        must(sha(data)==target_sha,'还原结果与官方摘要不同')
    except (Stop,ValueError,OverflowError,zipfile.BadZipFile,struct.error,zlib.error,csv.Error,UnicodeError) as err:
        raise Stop(f"停止，不生成文件：{err}；收到{pool.bytes}字节/{len(pool.log)}次") from err
    must(len(data)==n and sha(data)==target_sha,'拒绝保存：最终长度或 SHA-256 不同')
    stats.update(bytes=pool.bytes,req=len(pool.log),log=pool.log)
    return data,stats
