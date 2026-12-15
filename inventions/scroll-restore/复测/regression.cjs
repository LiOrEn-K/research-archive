const A=require('./S4.cjs'),B=require('./S5b.cjs'),{chromium}=require('playwright'),{PNG}=require('pngjs'),assert=require('assert/strict');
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

(async()=>{const b=await chromium.launch({channel:'chrome',headless:true,ignoreDefaultArgs:['--hide-scrollbars']});
try{
 let {html,H,W,pos}=pageSpec(26);
 const p=await b.newPage({viewport:{width:W,height:H},deviceScaleFactor:1});await p.setContent(html+'<style>@media(max-height:800px){body:after{display:block;content:"";height:96px}}</style>');await p.evaluate(()=>document.fonts.ready);
 const ims=[];for(const z of pos){await p.evaluate(z=>scrollTo(0,z),z);ims.push(PNG.sync.read(await p.screenshot()))}
 const t=B.read(ims),g=B.graph(t.rows,t.tops,t.bars[0][1]);
 assert.equal(g.status,'ambiguous');assert.equal(A.robustPlan(g).h,797);assert.equal(B.robustPlan(g).h,858);
 for(let h of [797,858]){
  await p.setViewportSize({width:W,height:h});
  let post=await p.evaluate(()=>[scrollY,document.scrollingElement.scrollHeight]);
  let x=PNG.sync.read(await p.screenshot()),v=A.guard(g,ims[5],x),w=B.guard(g,ims[5],x);
  console.log(h,post,v.status,v.ref?.at(-1),w.status,w.ref?.at(-1));
  if(h===797){assert.equal(v.ref[5],2006);assert.equal(w.status,'drift')}
  else assert.deepEqual(w.ref,pos);
 }
 await p.setViewportSize({width:W,height:797});await p.setContent(html);await p.evaluate(z=>scrollTo(0,z),pos[5]);
 let x=PNG.sync.read(await p.screenshot()),idx=4*(145*W+408);
 assert.deepEqual(A.guard(g,ims[5],x).ref,pos);
 x.data.copy(x.data,idx,idx+W*4,idx+W*4+4);assert.equal(A.guard(g,ims[5],x).ref[5],2006);assert.throws(()=>B.guard(g,ims[5],x),/五列/);
 x.data[415*4+3]=0;assert.equal(B.guard(g,ims[5],x).status,'transparent');
 console.log('one-pixel and transparency tests passed')
}finally{await b.close()}})().catch(e=>{console.error(e);process.exitCode=1})
