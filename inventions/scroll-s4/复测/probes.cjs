// Reconstruct reproducible test inputs in a NEW local directory. No screenshot API outside the generated test page.
const {chromium}=require('playwright'),fs=require('fs'),P=require('path');
const root=P.resolve(process.argv[2]||'capture'),limit=Number(process.argv[3]||72);
if(fs.existsSync(root)&&fs.readdirSync(root).length)throw Error('Choose an empty directory for the screenshots.');
fs.mkdirSync(root,{recursive:true});
const {PNG}=require('pngjs'),R=require('./core.cjs');const read=p=>PNG.sync.read(fs.readFileSync(p));
// Same budget, same D,t, same height set, different objectives.
function alt(g,cap=1120){
 const {H,witnesses:w}=g,bH=Math.min(cap,H+360);
 let pos,scale,ps=Infinity,ss=Infinity;
 for(let h=Math.max(240,H-220);h<=bH;h++){
  if(Math.abs(h-H)<8)continue;
  const l=new Map(),p=new Map(),seen=new Set();
  let valid=true;
  for(const o of w){
   const keys=R.signals(o,h);
   if(!keys){valid=false;break}
   for(const k of keys)p.set(k,(p.get(k)||0)+1);
   if(!seen.has(o.L)){
    seen.add(o.L);
    for(const t of new Set(keys.map(k=>Math.floor(k/5000))))l.set(t,(l.get(t)||0)+1);
   }
  }
  if(!valid)continue;
  const size=map=>[...map.values()].reduce((a,b)=>a+b*b,0)+Math.abs(h-H)/1000;
  const x=size(p),y=size(l);
  if(x<ps){ps=x;pos=h}
  if(y<ss){ss=y;scale=h}
 }
 return {scale,pos}
}
function pageSpec(id){
 const neg=id>=60,kind=neg?'gap':['dense','repeated','islands'][id%3],i=neg?id-60:Math.floor(id/3);
 const H=[610,688,754,826,900][i%5],W=[416,502,592,632][i%4],pitch=[14,16,18,20][Math.floor(i/5)],times=[13,16,18,20,22][i%5];
 const moves=[.48,.52,.34,.46,.57].map((v,j)=>Math.round(H*(v+(((i+11)*(j+5))%11-5)*.019)));
 if(neg)moves[3]=H+4*pitch;
 let pos=[0];for(let x of moves)pos.push(pos.at(-1)+x);
 let end=pos[5]+H;
 const N=Math.ceil(Math.max(H*times,end+H)/pitch);
 const html=['<!doctype html><meta charset=utf-8><style>*{box-sizing:border-box}body,html{margin:0;padding:0;background:white}main{width:',W-15,'px}p{margin:0;height:',pitch,'px;line-height:',pitch-1,'px;display:grid;grid-template-columns:26% 39% 17% 18%;font-family:Consolas,"Microsoft Yahei",sans-serif;font-size:10px;border-bottom:1px solid #a5bacc;background:#f2f6f9;color:#294352}b,i,span,em{font-style:normal;border-right:1px solid #d5e2eb;padding-left:11px}b{background:#dcece9;color:#21655e}p.rep{background:white}p.r{background:#fbecd8}p.r b{background:#fbd6aa;color:#833f1f}</style><main>'];
 for(let n=0;n<N;n++){
  let y=n*pitch,uniq=kind==='dense'||y<H*.83||kind==='islands'&&y>end-H*.97;
  let s=uniq?['段 '+String(8100+n),'通道 '+(n%7+1)+'  •  检查点 '+n,(18+(n*23%100)/10).toFixed(1),n%6?'记录':'校准']:['通道 02','无变化   NV','0.00','保持'];
  html.push('<p class="'+(uniq?(n%6?'':'r'):'rep')+'"><b>'+s[0]+'</b><i>'+s[1]+'</i><span>'+s[2]+'</span><em>'+s[3]+'</em></p>');
 }
 html.push('</main>');return {id,kind,H,W,pitch,N,end,pos,html:html.join('')}
}
(async()=>{let b=await chromium.launch({channel:'chrome',headless:true,ignoreDefaultArgs:['--hide-scrollbars'],args:['--disable-features=OverlayScrollbar']});
try{let p=await b.newPage({deviceScaleFactor:1});
for(let id=0;id<limit;id++){
 let {html,...info}=pageSpec(id),{H,W,pos,end}=info,dir=P.join(root,'T'+String(id).padStart(2,'0'));
 fs.mkdirSync(dir,{recursive:true});
 await p.setViewportSize({width:W,height:H});await p.setContent(html);
 const metrics=await p.evaluate(async()=>{await document.fonts.ready;return [document.documentElement.clientWidth,document.documentElement.scrollHeight]});
 if(W-metrics[0]!==15)throw Error('This benchmark requires a Windows-style 15px track, got '+(W-metrics[0]));
 for(let i=0;i<pos.length;i++){
  let got=await p.evaluate(async a=>{window.scrollTo(0,a);await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));return scrollY},pos[i]);
  if(got!==pos[i])throw Error('clipping');
  await p.screenshot({path:P.join(dir,'0'+i+'.png')})
 }
 const imgs=pos.map((_,i)=>read(P.join(dir,'0'+i+'.png')));
 const t=R.read(imgs),g=R.graph(t.rows,t.tops,t.bars[0][1]);
 const plan=R.plan(g),trial={};
 if(g.status==='ambiguous'){
  for(const [name,height]of Object.entries({fixed:H+120,largest:Math.min(1120,H+360),...alt(g),smart:plan?.h,S4:R.robustPlan(g)?.h})){
   if(!height)continue;
   await p.setViewportSize({width:W,height});
   const state=await p.evaluate(()=>[scrollY,document.scrollingElement.scrollHeight,document.documentElement.clientWidth]);
   if(state[0]!==pos[5]||state[1]!==metrics[1]||state[2]!==metrics[0])throw Error('invalid page reflow');
   const pic=await p.screenshot({path:P.join(dir,name+'.png')});
   trial[name]={height,status:R.probe(g,imgs[5],PNG.sync.read(pic)).status};
   await p.setViewportSize({width:W,height:H})
  }
 }
 // Reference is re-rendered in a separate, vertically expanded viewport.
 await p.setViewportSize({width:W,height:end});await p.evaluate(()=>scrollTo(0,0));
 await p.screenshot({path:P.join(dir,'truth.png'),clip:{x:0,y:0,width:W-15,height:end}});
 fs.writeFileSync(P.join(dir,'spec.json'),JSON.stringify({...info,metrics,trial,plan,version:b.version()}));
 if(id%10===0)console.log('render',id);
}
}finally{await b.close()}})().catch(e=>{console.error(e);process.exitCode=1})