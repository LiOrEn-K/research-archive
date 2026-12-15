// Reconstruct reproducible test inputs in a NEW local directory. No screenshot API outside the generated test page.
const {chromium}=require('playwright'),fs=require('fs'),P=require('path');
const root=P.resolve(process.argv[2]||'capture'),limit=Number(process.argv[3]||60);
if(fs.existsSync(root)&&fs.readdirSync(root).length)throw Error('Choose an empty directory for the screenshots.');
fs.mkdirSync(root,{recursive:true});
function pageSpec(id){
 const neg=id>=48,kind=neg?'gap':['records','periodic','island'][id%3],i=neg?id-48:Math.floor(id/3);
 const H=[480,540,600,630][i%4],W=[420,480,522,440][i%4],pitch=[24,20,28,32,22,26,30,18][i%8],times=[5,6,7,8,6,7,10,9,8,9,7,6,10,11,12,14][i];
 const moves=[.56,.42,.53,.49,.43].map((v,j)=>Math.round(H*(v+(((i+2)*(j+3))%7-3)*.018)));
 if(neg)moves[2]=H+pitch*(1+i%2);
 let pos=[0];for(let x of moves)pos.push(pos.at(-1)+x);
 let end=pos[5]+H;
 const N=Math.ceil(Math.max(H*times,end+H)/pitch);
 const html=['<!doctype html><meta charset=utf-8><style>*{box-sizing:border-box}body,html{margin:0;padding:0;background:white}main{width:',W-15,'px}p{margin:0;height:',pitch,'px;line-height:',pitch-1,'px;display:grid;grid-template-columns:26% 39% 17% 18%;font-family:Consolas,"Microsoft Yahei",sans-serif;font-size:12px;border-bottom:1px solid #d6e0e5;background:#f2f6f9;color:#294352}b,i,span,em{font-style:normal;border-right:1px solid #d5e2eb;padding-left:11px}b{background:#dcece9;color:#21655e}p.rep{background:white}p.r{background:#fbecd8}p.r b{background:#fbd6aa;color:#833f1f}</style><main>'];
 for(let n=0;n<N;n++){
  let y=n*pitch,uniq=kind==='records'||y<H*.92||kind==='island'&&y>end-H*.96;
  let s=uniq?['批次 '+String(8100+n),'通道 '+(n%7+1)+'  •  检查点 '+n,(18+(n*23%100)/10).toFixed(1),n%6?'记录':'校准']:['通道 02','待机  /  IDLE','0.00','保持'];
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
 // Reference is re-rendered in a separate, vertically expanded viewport.
 await p.setViewportSize({width:W,height:end});await p.evaluate(()=>scrollTo(0,0));
 await p.screenshot({path:P.join(dir,'truth.png'),clip:{x:0,y:0,width:W-15,height:end}});
 fs.writeFileSync(P.join(dir,'spec.json'),JSON.stringify({...info,metrics,version:b.version()}));
 if(id%10===0)console.log('render',id);
}
}finally{await b.close()}})().catch(e=>{console.error(e);process.exitCode=1})