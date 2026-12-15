'use strict';
const fs=require('fs'),P=require('path'),{pathToFileURL}=require('url'),assert=require('assert/strict'),{PNG}=require('pngjs'),hash=b=>require('crypto').createHash('sha256').update(b).digest('hex'),{chromium}=require('playwright'),A=require('./S4.cjs'),B=require('./S5b.cjs');
const input=process.argv[2],root=process.argv[3],mode=process.argv[4],specs=[];
if(!input||!root||fs.existsSync(root))throw Error('use a new folder');
if(mode==='energy'){
 const raw=fs.readFileSync(input,'utf8'),lines=raw.trim().split(/\r?\n/).slice(1).map(s=>s.split(',').map(t=>t.replaceAll('"','')));
 assert.equal(hash(Buffer.from(raw)),'2820bf712ad0275cb18b85a05250926100d8e65ebb9f4d2d016ca91ea152a25d');
 assert.equal(lines.length,19735);assert(lines.every(a=>/^ *\d+$/.test(a[2])));
 for(let i=0;i<19;i++)for(let dated of [0,1]){
  const week=lines.slice(i*1008,i*1008+1008);
  let text=week.map(a=>(dated?a[0].replaceAll('"','')+'  ':'')+a[2]+'\n').join('');
  const rng=k=>parseInt(hash(i+':'+dated+':'+k+':20261213').slice(0,8),16)/4294967296;
  const H=dated?Math.floor(680+220*rng('height')):784,pos=[0];for(let k=0;k<5;k++)pos.push(pos.at(-1)+Math.round(H*(.42+.21*rng(k))));
  specs.push({id:'V'+String(i+1).padStart(2,'0')+(dated?'B':'A'),text:week.map(a=>a[2]+'\n').join(''),kind:dated?'varyBoth':'varyPos',date:week[0][0],H,W:406,pos})
 }
}else{
 for(let id of fs.readdirSync(input).filter(d=>/^H\d+$/.test(d)).sort()){
  const src=P.join(input,id),m=JSON.parse(fs.readFileSync(P.join(src,'meta.json')));
  specs.push({id,text:fs.readFileSync(P.join(src,'view.txt'),'utf8'),kind:m.i?'label':'subject',H:m.H,W:m.W,pos:m.pos,src})
 }
}
fs.mkdirSync(root,{recursive:true});
function raster(p,z,w){let a=new PNG({width:w,height:z.at(-1)+p[0].height});for(let i=0;i<p.length;i++)PNG.bitblt(p[i],a,0,0,w,p[i].height,0,z[i]);return a}
function graph(R,p,anchor=false){
 let t=R.read(p);return anchor&&t.bars[0][1]===17?R.anchor(t.rows,t.tops,17):R.graph(t.rows,t.tops,t.bars[0][1])
}
async function run(b,s){
 const {id,kind,H,W,text,pos,src}=s;
 const dir=P.join(root,id);fs.mkdirSync(dir);const file=P.join(dir,'view.txt');fs.writeFileSync(file,text);
 const p=await b.newPage({viewport:{width:W,height:H},deviceScaleFactor:1});
 try{
 const result={id,kind,sha:hash(Buffer.from(text)),version:b.version(),H,W};
 let hashes={};const store=(k,d)=>{fs.writeFileSync(P.join(dir,k+'.png'),d);hashes[k]=hash(d);return PNG.sync.read(d)};
 const load=k=>store(k,fs.readFileSync(P.join(src,k+'.png')));
 await p.goto(pathToFileURL(P.resolve(file)).href);await p.evaluate(()=>document.fonts.ready);
 const scroll=t=>p.evaluate(async z=>{scrollTo(0,z);await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));return scrollY},t);
 const f=[];
 for(let i=0;i<pos.length;i++){
   if(src)f.push(load('i'+i));
   else{assert.equal(await scroll(pos[i]),pos[i]);f.push(store('i'+i,await p.screenshot()))}
 }
 const t=B.read(f),g=graph(B,f),a=graph(A,f),visual=t.rows.slice(1).map((r,j)=>B.steps(t.rows[j],r,32)),first=visual.findIndex(o=>o.length>1);
 result.multi=visual.map(c=>c.length).join(':');result.bar=t.tops.join(':');
 const greedy=[0];for(const v of visual)greedy.push(greedy.at(-1)+v[0]);
 const outputs={greedy:{status:'pass',ref:greedy},unique:first<0?{status:'pass',ref:greedy}:{status:'unclear'},base:g,anchor:graph(B,f,true),S4:a,change:g,plus120:g,mid:g,zone:g};
 let alternative=null,extraAt=null,attempts=0;
 if(g.status==='ambiguous'){
  const heights={S4:A.robustPlan(a)?.h,change:B.robustPlan(g)?.h,plus120:H+120,fixed1038:1038,large:Math.min(1120,H+360),S4checked:A.robustPlan(a)?.h,jitter:B.robustPlan(g)?.h?B.robustPlan(g).h+3:null};
  for(let [k,h] of Object.entries(heights)){
   if(!h)continue;
   await scroll(pos[5]);await p.setViewportSize({width:W,height:h});assert.equal(await p.evaluate(()=>scrollY),pos[5]);
   const add=store(k,await p.screenshot());result[k+'H']=h;
   outputs[k]=k==='S4'?A.guard(a,f[5],add):B.guard(g,f[5],add);
   await p.setViewportSize({width:W,height:H});
  }
  if(first>=0){
   // give the simple comparator the exact hidden positions (an optimistic upper-quality action)
   let z=Math.round((pos[first]+pos[first+1])/2);assert.equal(await scroll(z),z);
   const mid=store('mid',await p.screenshot());alternative=[...f.slice(0,first+1),mid,...f.slice(first+1)];
   outputs.mid=graph(B,alternative);
   outputs.midExtra=B.extra(g,f,mid);
   result.midY=B.bar(mid)[0];result.first=first
  }
  const guide=B.target(g,t);
  if(guide){
   const {lo,hi,y}=guide;result.zoneY=lo+':'+hi;
   // feedback uses visible scrollbar pixels only. Keep separate from one-shot metrics.
   let guess=Math.round((y-18)*H/t.bars[0][1]);
   for(let j=0;j<4;j++){
    await scroll(guess);const pic=await p.screenshot(),im=PNG.sync.read(pic),actual=B.bar(im)[0];
    attempts++;
    if(j===0){outputs.one=B.extra(g,f,im);result.oneY=actual;store('one',pic)}
    if(actual>=lo&&actual<=hi||j===3){store('zone',pic);result.actual=actual;extraAt=await p.evaluate(()=>scrollY);outputs.zone=B.extra(g,f,im);break}
    guess+=Math.round((y-actual)*H/t.bars[0][1])
   }
  }
 }
 // No fair one-shot advantage from taking more pictures.
 outputs.one??=g;outputs.midExtra??=g;
 const late=[f[0],f[1],f[2],f[5]];assert(pos[5]-pos[2]>H);result.gap=graph(B,late,true).status;assert.notEqual(result.gap,'pass');
 await scroll(0);
 const cdp=await p.context().newCDPSession(p);
 const ref=store('ref',Buffer.from((await cdp.send('Page.captureScreenshot',{captureBeyondViewport:true,fromSurface:true,format:'png',clip:{x:0,y:0,width:W-15,height:H+pos[5],scale:1}})).data,'base64'));
 if(src)assert.deepEqual(ref.data,PNG.sync.read(fs.readFileSync(P.join(src,'ref.png'))).data);
 const good=(pics,z)=>{let v=raster(pics,z,W-15);return v.height===ref.height&&v.width===ref.width&&v.data.equals(ref.data)};
 assert(good(f,pos));for(let j=0;j<f.length;j++){let a=raster([f[j]],[0],W-15);assert(a.data.equals(ref.data.subarray(pos[j]*(W-15)*4,(pos[j]+H)*(W-15)*4)))}
 for(let [k,q] of Object.entries(outputs)){
  result[k]=q.status==='pass'?good(k==='mid'&&alternative?alternative:f,q.ref)?'ok':'WRONG':q.status;
  if(k!=='greedy')assert.notEqual(result[k],'WRONG',id+' '+k);
 }
 for(let k of ['large','fixed1038','S4checked','jitter'])result[k]??=result.base;
 result.release=result.zoneY?result.one:g.status==='ambiguous'?result.change:result.anchor;
 result.attempts=attempts;
 fs.writeFileSync(P.join(dir,'meta.json'),JSON.stringify({result,pos,extraAt,hashes},null,2));console.log(id,result.base,result.S4,result.mid,result.release)
 }finally{await p.close()}
}
(async()=>{const b=await chromium.launch({channel:'chrome',headless:true,ignoreDefaultArgs:['--hide-scrollbars']});try{let j=0;await Promise.all([0,1].map(async()=>{while(j<specs.length){const s=specs[j++];await run(b,s)}}))}finally{await b.close()}})().catch(e=>{console.error(e);process.exitCode=1})