/* RowProof S5. Input: byte-exact row IDs, observed scrollbar tops (pixels).
   In optional clamp mode only, a separate two-overlap condition is required.
   NO telemetry, injected DOM content, OCR, scroll offset or network requests. */
const RowProof=(()=>{
'use strict';
const EPS=1e-10;
function indexRows(imgs,width){
 const bank=new Map();let id=0;const data=imgs.map(p=>new Uint32Array(p.data.buffer,p.data.byteOffset,p.data.length/4));
 return imgs.map((p,i)=>{const a=data[i],out=new Int32Array(p.height);
 for(let y=0;y<p.height;y++){
  const x=p.width*y; let h=2166136261;
  for(let j=0;j<width;j++)h=Math.imul(h^a[x+j],16777619);
  let bucket=bank.get(h);if(!bucket)bank.set(h,bucket=[]);let r=0;
  next:for(const o of bucket){
   const d=data[o.i];for(let j=0;j<width;j++){if(a[x+j]!==d[o.x+j])continue next}
   r=o.id;break
  }
  if(!r){r=++id;bucket.push({x,i,id:r})}out[y]=r
 }return out});
}
// Find all prefix/suffix matches including zero shift. Linear in height.
function steps(a,b,m){
 const h=a.length,z=new Int32Array(h*2+1),pi=new Int32Array(z.length);
 z.set(b);z[h]=-1;z.set(a,h+1);
 for(let i=1,j=0;i<z.length;i++){while(j&&z[j]!==z[i])j=pi[j-1];if(z[j]===z[i])j++;pi[i]=j}
 const res=[];for(let n=pi[pi.length-1];n>=m;n=pi[n-1])res.push(h-n);return res
}
const valid=(l,u)=>u>0&&l<=u+EPS;
function one(d,y,q){
 if(!d)return y<=q?[0,1]:null;
 const l=Math.max(0,(y-q)/d),u=Math.min(1,(y+q)/d);
 return valid(l,u)?[l,u]:null
}
function merge(a){
 const out=[];a.sort((x,y)=>x[0]-y[0]);
 for(const [l,h]of a){let v=out[out.length-1];if(v&&v[1]+EPS>=l)v[1]=Math.max(v[1],h);else out.push([l,h])}
 return out
}
function intersect(a,b){
 let i=0,j=0,out=[];
 while(i<a.length&&j<b.length){
  const l=Math.max(a[i][0],b[j][0]),h=Math.min(a[i][1],b[j][1]);
  if(valid(l,h))out.push([l,h]);if(a[i][1]<b[j][1])i++;else j++
 }return merge(out)
}
function raster(rows,z){
 let h=rows[0].length,a=new Int32Array(h+z[z.length-1]);
 a.set(rows[0]);for(let i=1;i<z.length;i++)a.set(rows[i].subarray?rows[i].subarray(h-z[i]+z[i-1]):rows[i].slice(h-z[i]+z[i-1]),h+z[i-1]);
 return a
}
function solve(rows,tops,anch=[],m=32,q=2,cap=120000,mode='full'){
 const n=rows.length,H=rows[0]?.length;
 if(n<2||n>32||tops.length!==n||rows.some(r=>r.length!==H)||!Number.isInteger(m)||m<1||m>H||!Number.isInteger(q)||q<0||tops.some((y,i)=>!Number.isInteger(y)||y<0||y>=H||i>0&&y<tops[i-1]))return {status:'input'};
 const pairs=[];let common=[[0,1]];
 for(let i=0;i<n-1;i++){
  let delta=tops[i+1]-tops[i],all=steps(rows[i],rows[i+1],m);
  const cand=all.map(d=>({d,a:one(d,delta,q)})).filter(o=>o.a);
  const tail=anch[i]?0:Math.min(1,(delta+q)/(H-m+1));
  const opts=cand.map(o=>o.a);if(tail>0)opts.push([0,tail]);
  common=intersect(common,merge(opts));
  pairs.push({delta,all,cand,tail,anchor:!!anch[i]})
 }
 let states=0,paths=0,ref=null,out=null,other=null,firstDiff=-1;
 const ret=(s,extra={})=>({status:s,states,paths,pairs,common,ref,other,firstDiff,...extra});
 if(!common.length)return ret('inconsistent');
 const risk=[];pairs.forEach((p,i)=>{if(p.tail>0&&common[0][0]<=p.tail+EPS)risk.push(i)});
 if(risk.length)return ret('gap',{risk});
 for(const p of pairs){p.live=p.cand.filter(o=>intersect(common,[o.a]).length).map(o=>o.d);if(!p.live.length)return ret('inconsistent')}
 const z=[0];let stop='';
 function visit(j,l,u){
  if(stop)return;
  if(j===n){
   paths++;
   if(!ref){ref=z.slice();out=raster(rows,z);return}
   other=z.slice();
   if(out.length!==H+z[n-1]){stop='ambiguous';return}
   for(let i=1;i<n;i++){
    for(let y=H-z[i]+z[i-1];y<H;y++){
     if(++states>cap){stop='budget';return}
     if(out[z[i]+y]!==rows[i][y]){firstDiff=z[i]+y;stop='ambiguous';return}
    }
   }
   return
  }
  for(const d of pairs[j-1].live){
   if(++states>cap){stop='budget';return}
   let lo=l,hi=u,t=z[j-1]+d;
   for(let h=mode==='pairphase'?j-1:0;h<j;h++){
    const p=one(t-z[h],tops[j]-tops[h],q);
    if(!p){hi=-1;break}
    lo=Math.max(lo,p[0]);hi=Math.min(hi,p[1]);if(!valid(lo,hi))break
   }
   if(!valid(lo,hi))continue;
   z.push(t);visit(j+1,lo,hi);z.pop();if(stop)return
  }
 }
 visit(1,0,1);
 if(stop)return ret(stop);
 return paths?ret('pass',{output:out}):ret('inconsistent')
}
// Trim a visible, single-colour vertical scrollbar. Reject multiple long segments.
function bar(img,margin=15){
 if(margin!==15)throw Error('只接受 15 px 经典竖栏。');
 const a=[12,14,15,17,19].map(m=>column(img,m));
 if(a.some(b=>b[0]!==a[0][0]||b[1]!==a[0][1]))throw Error('滑块边界在五列上不一致，停止。');
 return a[0]
}
function column(img,margin){
 let {data:d,width:w,height:h}=img,x=w-Math.ceil(margin/2);
 if(x<0||x>=w)throw Error('采样列不在图中');
 let col=[],count=new Map(),base,n=0;
 for(let y=0;y<h;y++){
  let p=(y*w+x)*4,c=(d[p]<<16)|(d[p+1]<<8)|d[p+2];
  if(d[p+3]!==255)throw Error('滚动条含透明像素');
  const m=(count.get(c)||0)+1;count.set(c,m);if(m>n){n=m;base=c}col.push(c)
 }
 if(n/h<.51)throw Error('轨道底色不占多数，无法辨认滑块');
 const dist=c=>Math.abs((base>>16)-(c>>16))+Math.abs(((base>>8)&255)-((c>>8)&255))+Math.abs((base&255)-(c&255));
 let b=-1,a=[];
 for(let y=0;y<=h;y++){
  if(y<h&&dist(col[y])>=72){if(b<0)b=y}
  else if(b>=0){if(y-b>=10)a.push([b,y-b]);b=-1}
 }
 if(a.length!==1)throw Error('没有找到唯一滑块，检查右栏宽度或裁图');
 return a[0]
}
function read(imgs,margin=15){
 if(imgs.length<2||imgs.length>20)throw Error('需要 2 到 20 张截图');
 const w=imgs[0].width,h=imgs[0].height;
 if(!Number.isInteger(margin)||margin<4||margin>64||w-margin<16||h<80||h>4096||w>4096||w*h*imgs.length>18000000)throw Error('检查尺寸、右栏宽度或缩小批次');
 if(imgs.some(a=>a.width!==w||a.height!==h))throw Error('截图尺寸不一致');
 for(const p of imgs){for(let j=3;j<p.data.length;j+=4)if(p.data[j]!==255)throw Error('仅接收完全不透明的截图')}
 const bars=imgs.map((p,i)=>{try{return bar(p,margin)}catch(e){throw Error('第 '+(i+1)+' 张：'+e.message)}});
 if(new Set(bars.map(v=>v[1])).size!==1)throw Error('滑块高度不一致，页面总长或轨道可能变化');
 if(bars.some((b,i)=>i&&b[0]<bars[i-1][0]))throw Error('滑块上移：请核对文件顺序，按向下滚动排列');
 return {W:w-margin,H:h,bars,rows:indexRows(imgs,w-margin),tops:bars.map(v=>v[0])}
}
// S2. Track with symmetric ends, starts at its true top, and an unclamped thumb.
// Integer D = document height minus viewport height, carried as intervals, not a point.
function inverse(rows,tops,thumb,m=32,cap=350000,mode='full'){
 const n=rows.length,H=rows[0]?.length,A=18,T=H-2*A,B=thumb,F=T-B,delta=1/512;
 if(n<2||n>20||!Number.isInteger(H)||H<80||H>4096||!Number.isInteger(m)||m<1||m>H||rows.some(v=>v.length!==H)||!Number.isInteger(B)||B<24||F<1||tops.length!==n||tops[0]!==A||tops.some((y,i)=>!Number.isInteger(y)||y<A||y>A+F||(i>0&&y<tops[i-1])))return {status:'profile'};
 const l0=Math.max(1,Math.ceil(T*H/(B+.5+delta)-H-EPS)),h0=Math.floor(T*H/(B-.5-delta)-H+EPS);
 if(l0>h0)return {status:'profile'};
 // The point 1 may also represent 0<position<1. z=0 is the specified first view.
 const range=tops.map((y,i)=>{const p=y-A;return p===0?[0,0]:[p===1?0:p-delta,Math.min(F,p+1+delta)]});
 let pairs=[],risk=[],states=0,paths=0,ref=null,other=null,out=null,firstDiff=-1,firstD=null,stop='';
 const ret=(status,extra={})=>({status,states,paths,pairs,risk,ref,other,firstDiff,firstD,doc:[l0+H,h0+H],...extra});
 for(let i=1;i<n;i++){
  let low=Math.max(0,Math.ceil((range[i][0]-range[i-1][1])*l0/F-EPS)),
      high=Math.floor((range[i][1]-range[i-1][0])*h0/F+EPS);
  const all=steps(rows[i-1],rows[i],m);
  if(high>H-m)risk.push(i-1);
  pairs.push({all,live:all.filter(d=>d>=low&&d<=high),low,high})
 }
 if(risk.length)return ret('gap');
 if(pairs.some(o=>!o.live.length))return ret('inconsistent');
 let z=[0];
 function visit(i,lo,hi){
  if(stop)return;
  if(i===n){
   paths++;
   if(!ref){ref=z.slice();out=raster(rows,z);firstD=[lo,hi];return}
   other=z.slice();
   if(out.length!==H+z[n-1]){stop='ambiguous';return}
   for(let u=1;u<n;u++){
    for(let v=H-z[u]+z[u-1];v<H;v++){
     if(++states>cap){stop='budget';return}
     if(out[z[u]+v]!==rows[u][v]){firstDiff=z[u]+v;stop='ambiguous';return}
    }
   }
   return
  }
  const [a,b]=range[i];
  for(let d of pairs[i-1].live){
   if(++states>cap){stop='budget';return}
   let t=z[i-1]+d;
   if((b===0)!==(t===0))continue;
   let l=Math.max(mode==='independent'?l0:lo,t,b>0?Math.ceil(t*F/b-EPS):0);
   let u=Math.min(mode==='independent'?h0:hi,a>0?Math.floor(t*F/a+EPS):h0);
   if(l>u)continue;
   z.push(t);visit(i+1,l,u);z.pop();if(stop)return
  }
 }
 visit(1,l0,h0);
 if(stop)return ret(stop);
 if(!paths)return ret('inconsistent');
 return ret('pass',{output:out})
}
// S3. For each surviving integer document height, merge paths by equal last position.
// An unequal already-drawn prefix cannot be repaired by appending more image rows.
function graph(rows,tops,thumb,m=32,cap=12000000){
 const n=rows.length,H=rows[0]?.length,A=18,T=H-2*A,B=thumb,F=T-B,delta=1/512;
 if(n<2||n>20||!Number.isInteger(H)||H<80||H>4096||!Number.isInteger(m)||m<1||m>H||rows.some(v=>v.length!==H)||!Number.isInteger(B)||B<24||F<1||tops.length!==n||tops[0]!==A||tops.some((y,i)=>!Number.isInteger(y)||y<A||y>A+F||(i>0&&y<tops[i-1])))return {status:'profile'};
 const l0=Math.max(1,Math.ceil(T*H/(B+.5+delta)-H-EPS)),h0=Math.floor(T*H/(B-.5-delta)-H+EPS);
 if(l0>h0)return {status:'profile'};
 // The point 1 may also represent 0<position<1. z=0 is the specified first view.
 const range=tops.map((y,i)=>{const p=y-A;return p===0?[0,0]:[p===1?0:p-delta,Math.min(F,p+1+delta)]});

 const cand=rows.slice(1).map((r,i)=>new Set(steps(rows[i],r,m)));
 const witnesses=[],classes=[],bins=new Map(),checked=new Map();
 let work=0,merged=0;
 function eql(path,other,j){
  if(path.join()===other.join())return true;
  const key=path.join()+'|'+other.join();
  if(checked.has(key))return checked.get(key);
  const o=raster(rows,path);
  for(let k=0;k<=j;k++)if(other[k]!==path[k]){
   work+=H;
   for(let r=0;r<H;r++)if(o[other[k]+r]!==rows[k][r]){checked.set(key,false);return false}
  }
  checked.set(key,true);return true
 }
 const fail=()=>({status:'budget',work});
 if(h0-l0>8000)return fail();
 for(let D=l0;D<=h0;D++){
  let prev=[{t:0,z:[0],multi:false,bad:false,gap:0}];
  for(let i=1;i<n;i++){
   const [a,b]=range[i],low=Math.max(b===0?0:1,Math.ceil(a*D/F-EPS)),high=Math.min(D,Math.floor(b*D/F+EPS));
   const next=[];
   if((high-low+1)*Math.max(1,prev.length)>cap-work)return fail();
   for(let t=low;t<=high;t++){
    let nd=null;
    for(const u of prev){
     work++;const d=t-u.t;
     if(d<0)continue;
     const hole=d>H-m;
     if(!hole&&!cand[i-1].has(d))continue;
     if(u.gap||hole){nd={t,gap:u.gap||i};break}
     let v=u.z.concat(t);
     if(!nd){nd={t,z:v,multi:u.multi,bad:u.bad,gap:0};continue}
     nd.multi=true;merged++;
     if(u.bad||(!nd.bad&&!eql(nd.z,v,i)))nd.bad=true;
     if(work>cap||checked.size>50000)return fail()
    }
    if(nd)next.push(nd)
   }
   prev=next;if(!prev.length)break
  }
  for(const u of prev){
   if(u.gap)return {status:'gap',risk:[u.gap-1],work};
   let id=-1;
   if(!u.bad){
    if(!bins.has(u.t))bins.set(u.t,[]);
    const bin=bins.get(u.t);
    id=bin.find(i=>eql(classes[i],u.z,n-1));
    if(id===undefined){id=classes.length;classes.push(u.z);bin.push(id)}
   }
   witnesses.push({L:D+H,t:u.t,id,multi:u.multi});
   if(work>cap||witnesses.length>20000||checked.size>50000)return fail()
  }
 }
 const base={H,last:rows[n-1],witnesses,classes,merged,work,doc:[l0+H,h0+H],counts:cand.map(c=>c.size)};
 return {...base,...decide(base,witnesses)}
}
function decide(g,set){
 if(!set.length)return {status:'inconsistent',ref:null};
 const id=set[0].id;
 if(id<0||set.some(o=>o.id!==id))return {status:'ambiguous',ref:null};
 return {status:'pass',ref:g.classes[id]}
}
// Predict all thumb length/top bins, allowing both sides of a quantizer boundary.
// The probe shares the last frame's unscaled origin. It is never included in the output.
function signals(o,height){
 let {L,t}=o,T=height-36,a=T*height/L,err=1/512,b0=Math.floor(a+.5-err),b1=Math.floor(a+.5+err),z=[];
 if(height+t>L||height>=L||b0<24||b1>=T||b1>=height*.48)return null;
 for(let b=b0;b<=b1;b++){
  const p=t*(T-b)/(L-height),lo=t?Math.max(1,Math.floor(p-err)):0,hi=t?Math.min(T-b,Math.max(1,Math.floor(p+err))):0;
  for(let y=lo;y<=hi;y++)z.push(b*5000+y+18)
 }
 return z
}
function plan(g,ceiling=1120){
 if(g.status!=='ambiguous'||g.witnesses.length>4800)return null;
 const {witnesses:ws,H}=g;let best=null;
 const h1=Math.min(ceiling,H+360),h0=Math.max(240,H-220);
 const stats=new Map();
 for(let h=h0;h<=h1;h++){
  if(Math.abs(h-H)<8)continue;
  const signalsMap=new Map();let bad=false;
  for(const w of ws){
   const s=signals(w,h);if(!s){bad=true;break}
   for(const code of s){
    const prev=signalsMap.get(code);
    if(prev===undefined)signalsMap.set(code,w.id);else if(prev!==w.id)signalsMap.set(code,-1)
   }
  }
  if(bad)continue;
  let good=0;for(const w of ws)if(signals(w,h).every(code=>signalsMap.get(code)>=0))good++;
  stats.set(h,good)
 }
 for(const [h,good]of stats){
  if(!good)continue;
  const robust=Math.min(good,stats.get(h-1)||0,stats.get(h+1)||0);
  const score=good*10+robust-Math.abs(h-H)/1000;
  if(!best||best.score<score)best={h,good,robust,score,total:ws.length}
 }
 return best
}
function probe(g,prior,img,margin=15){
 if(g.status!=='ambiguous'||!g.witnesses||img.width!==prior.width||img.height===prior.height||img.height<80||img.height>4096)return {status:'probe'};
 const w=img.width,top=Math.min(img.height,prior.height);
 for(let y=0;y<top;y++)for(let x=0;x<w-margin;x++){
  const s=(w*y+x)*4;
  for(let k=0;k<4;k++)if(prior.data[s+k]!==img.data[s+k])return {status:'changed'}
 }
 const [p,b]=bar(img,margin);
 let hit=[];
 for(const state of g.witnesses){
  const bins=signals(state,img.height);
  if(!bins)return {status:'probe'};
  if(bins.includes(b*5000+p))hit.push(state)
 }
 return {...decide(g,hit),bar:[p,b],left:hit.length}
}
// Extra adversarial check for manual captures: even when the two prefixes match,
// let the probe have moved to *any* scroll origin consistent with its own bar.
// A candidate cannot be eliminated if the views could have disjoint contents.
function guard(g,prior,img,margin=15){
 for(let i=3;i<img.data.length;i+=4)if(img.data[i]!==255)return {status:'transparent'};
 const first=probe(g,prior,img,margin);
 if(first.status!=='pass')return first;
 const h=img.height,H=prior.height,W=prior.width,crop=W-margin,[y,b]=first.bar,err=1/512,T=h-36,p=y-18;
 if(p<0||p>T-b||b<24||T<=b)return {status:'probe'};
 let work=0;
 const hold=new Map(),u=new Uint32Array(prior.data.buffer,prior.data.byteOffset,prior.data.length/4),v=new Uint32Array(img.data.buffer,img.data.byteOffset,img.data.length/4);
 function fits(d){
  if(hold.has(d))return hold.get(d);
  const a=Math.max(0,d),e=Math.min(H,h+d);
  for(let i=a;i<e;i++){
   work+=crop;if(work>24000000)return true;
   for(let j=0;j<crop;j++)if(u[i*W+j]!==v[(i-d)*W+j]){hold.set(d,false);return false}
  }
  hold.set(d,true);return true
 }
 let hits=[];
 for(const o of g.witnesses){
  const f=bound(o,h,p,b);if(!f)continue;
  const l=f[0]+o.t,r=f[1]+o.t;
  for(let z=l;z<=r;z++){
   if(++work>24000000)return {status:'budget'};
   if(fits(z-o.t)){hits.push(o);break}
  }
  if(work>24000000)return {status:'budget'};
 }
 const checked=decide(g,hits);
 if(checked.status!=='pass'||checked.ref!==first.ref)return {status:'drift',bar:first.bar,left:hits.length};
 return {...first,left:hits.length}
}
// S4. Predict which measurement bins can be imitated by a shift of periodic content.
function runLengths(arr){
 const n=arr.length,z=new Int32Array(n);z[0]=n;
 for(let i=1,l=0,r=0;i<n;i++){
  if(i<r)z[i]=Math.min(r-i,z[i-l]);
  while(i+z[i]<n&&arr[i+z[i]]===arr[z[i]])z[i]++;
  if(i+z[i]>r){l=i;r=i+z[i]}
 }
 return z
}
// Use only the observed new thumb and viewport to bound the second document.
// It need not have the same total height as the original. No unchanged-L pruning.
function bound(o,h,p,b){
 const T=h-36,err=1/512,F=T-b;
 if(b<24||F<1||p<0||p>F)return null;
 const a=Math.max(1,Math.ceil(T*h/(b+.5+err)-EPS)-h),u=Math.floor(T*h/(b-.5-err)+EPS)-h;
 if(u<a)return null;
 const l=p===0?0:Math.max(1,Math.ceil((p===1?0:p-err)*a/F-EPS));
 const r=p===0?0:Math.min(u,Math.floor((p+1+err)*u/F+EPS));
 return l>r?null:[l-o.t,r-o.t]
}
function robustPlan(g,ceiling=1120){
 if(g.status!=='ambiguous'||!g.witnesses.length||g.witnesses.length>3600||!g.last)return null;
 const {H,witnesses:ws}=g,z=runLengths(g.last),pre=new Int32Array(2*H+1);
 const h1=Math.min(ceiling,H+360),h0=Math.max(240,H-220);
 const stats=new Map();let best=null,work=0;
 for(let h=h0;h<=h1;h++){
  if(Math.abs(h-H)<8)continue;
  let bad=false;const bins=new Map(),expected=[];
  for(const o of ws){
   const ks=signals(o,h);
   if(!ks){bad=true;break}
   expected.push(ks);
   for(const code of ks)bins.set(code,null)
  }
  if(bad)continue;
  if((work+=bins.size*ws.length)>16000000)return null;
  const m=Math.min(h,H);
  for(let i=1-m;i<H;i++){
   const ok=i<0?z[-i]>=m+i:z[i]>=Math.min(m,H-i);
   pre[H+i+1]=(i===1-m?0:pre[H+i])+(ok?1:0)
  }
  for(const code of bins.keys()){
   let id=null;const p=code%5000-18,b=Math.floor(code/5000);
   for(const o of ws){
    const f=bound(o,h,p,b);if(!f)continue;
    const [l,r]=f;
    if(l<=-m||r>=H||pre[H+r+1]>(l===1-m?0:pre[H+l])){
     if(o.id<0||id!==null&&id!==o.id){id=-1;break}
     id=o.id
    }
   }
   bins.set(code,id)
  }
  let good=0;
  for(let j=0;j<ws.length;j++)if(ws[j].id>=0&&expected[j].every(code=>bins.get(code)===ws[j].id))good++;
  stats.set(h,good)
 }
 for(const [h,good] of stats){
  const robust=Math.min(good,stats.get(h-1)||0,stats.get(h+1)||0);
  const score=good*10+robust-Math.abs(h-H)/1000;
  if(!best||best.score<score)best={h,good,robust,score,total:ws.length}
 }
 return best?.good?best:null
}
// The 17px clamp tells us only a lower bound for D. External condition:
// the first THREE frames form two consecutive >=32px overlaps, confirmed at capture.
// We use the first two to calibrate the range, never assuming further overlap.
function anchor(rows,tops,B,m=32){
 const H=rows[0].length,T=H-36,F=T-B,e=1/512;
 if(B!==17||H<240||rows.length<3||tops[0]!==18||tops.some((y,i)=>y<18||y>18+F||(i&&y<tops[i-1]))||rows.some(v=>v.length!==H))return {status:'profile'};
 const pairs=rows.slice(1).map((r,i)=>steps(rows[i],r,m));
 const d0=Math.max(1,Math.ceil(T*H/(B+.5+e)-H-EPS));
 let list=[{z:[0],lo:d0,hi:Infinity}],work=0;
 for(let j=1;j<rows.length;j++){
  let next=[],p=tops[j]-18,A=p<=1?0:p-e,C=p?Math.min(F,p+1+e):0;
  for(const s of list){
   const z=s.z[j-1];
   if(j>2){
    // Outer upper bound: a hole stays possible unless this bound excludes it.
    if(!Number.isFinite(s.hi)||Math.floor(C*s.hi/F+EPS)-z>H-m)return {status:'gap',risk:[j-1]};
   }
   for(const step of pairs[j-1]){
    if(++work>80000||next.length>=4000)return {status:'budget'};
    let t=z+step;if((p===0)!==(t===0))continue;
    const lo=Math.max(s.lo,t,p?Math.ceil(t*F/C-EPS):0),hi=Math.min(s.hi,A?Math.floor(t*F/A+EPS):Infinity);
    if(lo<=hi)next.push({z:s.z.concat(t),lo,hi})
   }
  }
  if(!next.length)return {status:'inconsistent'};
  list=next;
 }
 if(list.some(s=>!Number.isFinite(s.hi)))return {status:'calibration'};
 const ref=list[0].z,expected=raster(rows,ref);
 for(const s of list.slice(1)){
   if((work+=expected.length)>8000000)return {status:'budget'};
   const a=raster(rows,s.z);
   if(a.length!==expected.length||a.some((v,i)=>v!==expected[i]))return {status:'unclear'}
 }
 return {status:'pass',ref,anchor:true,count:list.length,range:[H+Math.min(...list.map(s=>s.lo)),H+Math.max(...list.map(s=>s.hi))]};
}
// S5b: target a scrollbar *interval* at the original height, with no access to actual scrollY.
// Rank every H-row window by exact equality via prefix doubling. No probabilistic hashes.
function ranks(arr,H){
 let bank=arr;
 function pair(a,b,d){let ids=new Map(),count=0;return a.map((v,i)=>{
   let z=new Int32Array(v.length-d);
   for(let j=0;j<z.length;j++){
    let key=v[j]*4000000+b[i][j+d];
    if(!ids.has(key))ids.set(key,++count);
    z[j]=ids.get(key)
   }return z
  })}
 let size=1;while(2*size<=H){bank=pair(bank,bank,size);size*=2}
 return size===H?bank:pair(bank,bank,H-size)
}
function brange(H,B,y,d){
 const e=1/512,F=H-36-B,p=y-18;
 if(p<0||p>F||F<1)return null;
 if(!p)return [0,0];
 return [Math.max(1,Math.ceil((p===1?0:p-e)*d.lo/F-EPS)),Math.min(d.hi,Math.floor((p+1+e)*d.hi/F+EPS))]
}
function envelopes(g){
 const a=g.classes.map(()=>({lo:Infinity,hi:0}));
 for(const w of g.witnesses){if(w.id<0)return null;let f=a[w.id];f.lo=Math.min(f.lo,w.L-g.H);f.hi=Math.max(f.hi,w.L-g.H)}
 return a
}
function target(g,t){
 if(g.status!=='ambiguous'||!g.classes||g.classes.length<2||g.classes.length>16)return null;
 const H=g.H,B=t.bars[0][1],env=envelopes(g);
 if(!env||g.classes.reduce((s,c)=>s+c.at(-1)+H,0)>180000)return null;
 const a=g.classes.map(z=>raster(t.rows,z)),bank=ranks(a,H);
 let best=null,run=null,work=0,count=0;
 for(let y=19;y<t.tops.at(-1);y++){
  const seen=new Map();let ok=true;
  outer:for(let k=0;k<env.length;k++){
   const range=brange(H,B,y,env[k]);
   if(!range||range[0]>range[1]||range[1]>=bank[k].length){ok=false;break}
   for(let i=range[0];i<=range[1];i++){
    if(++work>1400000)return null;
    const code=bank[k][i];if(seen.has(code)&&seen.get(code)!==k){ok=false;break outer}seen.set(code,k)
   }
  }
  if(ok){count++;if(!run)run={lo:y};run.hi=y;
   if(!best||run.hi-run.lo>best.hi-best.lo)best={...run}
  }else run=null
 }
 return best?{...best,y:Math.floor((best.lo+best.hi)/2),count}:null
}
function extra(g,originals,img){
 if(g.status!=='ambiguous'||img.height!==originals[0].height||img.width!==originals[0].width||!g.classes||g.classes.length>16)return {status:'probe'};
 const env=envelopes(g);if(!env)return {status:'unclear'};
 for(let k=3;k<img.data.length;k+=4)if(img.data[k]!==255)return {status:'transparent'};
 const [y,B]=bar(img);if(B!==bar(originals[0])[1])return {status:'changed'};
 const all=indexRows(originals.concat(img),img.width-15),probeRows=all.pop(),hits=[];
 let work=0;
 for(let k=0;k<env.length;k++){
  const data=raster(all,g.classes[k]),bounds=brange(g.H,B,y,env[k]);
  if(!bounds)return {status:'profile'};
  for(let z=bounds[0];z<=bounds[1];z++){
   if((work+=g.H)>12000000)return {status:'budget'};
   if(z+g.H>data.length)return {status:'unclear'};
   if(probeRows.every((x,i)=>data[z+i]===x)){hits.push(k);break}
  }
 }
 return hits.length===1?{status:'pass',ref:g.classes[hits[0]],bar:[y,B],bridge:true}:{status:hits.length?'unclear':'inconsistent'}
}
return {target,extra,anchor,robustPlan,guard,graph,probe,signals,plan,read,bar,inverse,solve,raster,steps,indexRows}
})();
if(typeof module!=='undefined')module.exports=RowProof;
