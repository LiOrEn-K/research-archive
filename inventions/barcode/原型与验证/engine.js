/* Code 128: 黑白交替的模块游程；数字表已与两份独立实现核对。 */
const RUNS="212222 222122 222221 121223 121322 131222 122213 122312 132212 221213 221312 231212 112232 122132 122231 113222 123122 123221 223211 221132 221231 213212 223112 312131 311222 321122 321221 312212 322112 322211 212123 212321 232121 111323 131123 131321 112313 132113 132311 211313 231113 231311 112133 112331 132131 113123 113321 133121 313121 211331 231131 213113 213311 213131 311123 311321 331121 312113 312311 332111 314111 221411 431111 111224 111422 121124 121421 141122 141221 112214 112412 122114 122411 142112 142211 241211 221114 413111 241112 134111 111242 121142 121241 114212 124112 124211 411212 421112 421211 212141 214121 412121 111143 111341 131141 114113 114311 411113 411311 113141 114131 311141 411131 211412 211214 211232 2331112".split(" ");
const MOD=RUNS.map(a=>Array.from(a,(v,i)=>(i%2?"0":"1").repeat(+v)).join(""));
const last=106, Q=103n, ALL=(1n<<Q)-1n, bit=k=>1n<<BigInt(k);
function rotateBack(bits,delta){let n=BigInt(delta%103);return (bits>>n)|((bits<<(Q-n))&ALL)}
function wordsB(t){const w=[104,...Array.from(t,z=>z.charCodeAt(0)-32)];return [...w,check(w),106]}
function check(w){return w.reduce((a,x,i)=>a+x*(i||1),0)%103}
function draw(w,x,p,W){
 let ink=w.map(a=>MOD[a]).join("").replace(/[01]/g,c=>c.repeat(p));
 return "0".repeat(x)+ink+"0".repeat(W-x-ink.length)
}
function run(o){
 const {text:t,bad,x=25,p=2,W=384,r=0}=o;
 if(typeof t!=="string"||!/^[A-Z0-9-]{4,28}$/.test(t))throw Error("请用 4 至 28 个大写字母、数字或短横线，不自动删改编号。");
 if(![x,p,W,r].every(Number.isSafeInteger)||p<2||p>6||W<128||W>1600||W%8||r<0||r>4)throw Error("画布宽 128–1600 且为 8 的倍数；每模块 2–6 点，误差 0–4 点。");
 if(!Array.isArray(bad)||bad.some(z=>!Number.isSafeInteger(z)||z<0||z>=W))throw Error("异常列应为 0 至 "+(W-1)+" 之间的整数。");
 const N=t.length, width=p*(11*N+35), checkX=x+(N+1)*11*p, stopX=checkX+11*p;
 if(x<10*p||W-x-width<10*p)throw Error("两侧静区各需至少 "+(10*p)+" 点，码体宽 "+width+" 点。请扩大画布或调整模板。");
 const no=new Set();
 for(const b of bad)for(let k=Math.max(0,b-r);k<=Math.min(W-1,b+r);k++)no.add(k);
 const masks=Array(N+3).fill(0);
 for(const b of no)if(b>=x&&b<x+width){
  const m=Math.floor((b-x)/p),slot=Math.min(Math.floor(m/11),N+2);masks[slot]|=1<<(m-11*slot)
 }
 const ok=(slot,v)=>(masks[slot]&MASK[v])===0;
 const base=wordsB(t), baseRow=draw(base,x,p,W),coll=row=>[...no].filter(k=>row[k]==="1").sort((a,b)=>a-b);
 const hit=coll(baseRow),info={t,x,p,W,r,width,checkX,stopX,base,hit,baseRow,protected:[...no].sort((a,b)=>a-b)};
 let allowed=0n;for(let h=0;h<103;h++)if(ok(N+1,h))allowed|=bit(h);
 const finish=(w,status)=>{
   const row=draw(w,x,p,W);
   if(coll(row).length||w.length!==N+3||check(w.slice(0,-2))!==w.at(-2)||w.at(-1)!==106||row.length!==W||row.indexOf('1')!==x||row.lastIndexOf('1')!==x+width-1)throw Error("终检错误，已阻止输出");
   return {...info,allowed:allowed.toString(16),status,w,row}
 };
 const stop=why=>({...info,allowed:allowed.toString(16),status:"拒印",why,w:null,row:null});
 if(!hit.length)return finish(base,"原码可用");
 if(!ok(N+2,106))return stop("停止符的固定黑条与保护列相交。");
 if(!allowed)return stop("没有校验图样能避开保护列。");
 const memo=new Map(),edgeCache=new Map();
 // i=已读字符数，j=已占用的正文码位（不含Start），s=当前码集。
 // 每条边至少消耗一个原字符；禁止空切换、结尾切换和A/B直接互切。
 function edges(i,j,s){
  const key=(i*32+j)*3+s;if(edgeCache.has(key))return edgeCache.get(key);
  const e=[];
  if(i<N&&j<N)for(const u of [s,...(s===2?[1,0]:[2])]){
   if(!i&&s!==u)continue;
   const d=u===2?2:1;
   if(d===2&&!/^[0-9]{2}$/.test(t.slice(i,i+2)))continue;
   const v=d===2?Number(t.slice(i,i+2)):t.charCodeAt(i)-32;
   const w=s===u?[v]:[101-u,v],L=w.length;
   if(j+L>N||w.some((c,b)=>!ok(j+1+b,c)))continue;
   e.push({w,delta:w.reduce((z,c,b)=>z+c*(j+1+b),0)%103,to:[i+d,j+L,u]});
  }
  edgeCache.set(key,e);return e
 }
 function viable(i,j,s){
  if(i===N||j===N)return i===N&&j===N?allowed:0n;
  let left=N-i,space=N-j;if(space*2<left||space>2*left)return 0n;
  const key=(i*32+j)*3+s;if(memo.has(key))return memo.get(key);
  let m=0n;for(const e of edges(i,j,s))m|=rotateBack(viable(...e.to),e.delta);
  memo.set(key,m);return m
 }
 for(const s of [1,0,2]){
  let c=103+s,a=[0,0,s],h=c%103;
  if(!ok(0,c)||!(viable(...a)&bit(h)))continue;
  const w=[c];while(a[0]<N){
   const e=edges(...a).find(e=>(viable(...e.to)&bit((h+e.delta)%103))!==0n);
   if(!e)throw Error("内部路径错误，未输出");
   w.push(...e.w);h=(h+e.delta)%103;a=e.to;
  }
  return finish([...w,h,106],"等宽改编")
 }
 return stop("限定码集和固定宽度下无解。保留拒印，换头或改版后再试。")
}
const MASK=MOD.map(s=>Array.from(s).reduce((m,c,i)=>m|(+c<<i),0));
function damage(row,bad){let a=Array.from(row);for(const b of bad)a[b]="0";return a.join("")}
function hex(row){return row.match(/.{8}/g).map(s=>parseInt(s,2).toString(16).padStart(2,'0')).join('').toUpperCase()}
function zpl(row){
 if(!row||row.length%8)throw Error("无可用点阵");
 const n=row.length/8,b=n*80;return "^XA^PW"+row.length+"^LL128^LH0,0^LS0^LT0^PON^FWN^LRN^FO0,24^GFA,"+b+","+b+","+n+","+hex(row).repeat(80)+"^FS^XZ\r\n"
}
if(typeof module!=="undefined")module.exports={run,wordsB,check,draw,zpl,damage,MOD};
