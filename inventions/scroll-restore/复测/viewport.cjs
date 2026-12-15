'use strict';
const {chromium}=require('playwright'),fs=require('node:fs'),crypto=require('crypto'),P=require('node:path'),{PNG}=require('pngjs');
const hash=b=>crypto.createHash('sha256').update(b).digest('hex');
const sources=['https://www.rfc-editor.org/rfc/rfc9110.txt','https://www.w3.org/TR/PNG/','https://www.sqlite.org/changes.html','https://www.iana.org/assignments/http-status-codes/http-status-codes.xhtml','https://www.iana.org/assignments/media-types/media-types.xhtml','https://www.gutenberg.org/cache/epub/11/pg11.txt','https://www.python.org/downloads/','https://www.openstreetmap.org/copyright','https://www.kernel.org/pub/linux/kernel/v6.x/','https://www.w3.org/TR/css-color-3/','https://docs.python.org/3/library/csv.html','https://www.unicode.org/Public/UCD/latest/ucd/Blocks.txt','https://www.rfc-editor.org/rfc/rfc3986.txt','https://archive.ics.uci.edu/dataset/240/human+activity+recognition+using+smartphones','https://raw.githubusercontent.com/plotly/datasets/master/2014_usa_states.csv','https://datahub.io/'];
const out=process.argv[2]||'away';
if(fs.existsSync(out))throw Error('Choose a new directory');fs.mkdirSync(out,{recursive:true});
const W=1040,H=768;
async function trial(b,u,i){
 if(![3,4,8,9].includes(i+1))return;
 const dir=P.join(out,'W'+String(i+1).padStart(2,'0'));fs.mkdirSync(dir);
 const p=await b.newPage({viewport:{width:W,height:H},deviceScaleFactor:1});
 const o={url:u,W,H,version:b.version(),pos:[],timeUTC:new Date().toISOString(),hashes:{}};
 const save=(id,bytes)=>{fs.writeFileSync(P.join(dir,id+'.png'),bytes);o.hashes[id]=hash(bytes)};
 try{
  let r=await p.goto(u,{waitUntil:'domcontentloaded',timeout:36000});o.http=r.status();o.final=p.url();if(!r.ok())throw Error('http '+r.status());
  await p.evaluate(()=>Promise.race([document.fonts.ready,new Promise(r=>setTimeout(r,5500))]));await p.waitForTimeout(1300);
  let [L,w,title]=await p.evaluate(()=>[document.scrollingElement.scrollHeight,document.documentElement.clientWidth,document.title]);Object.assign(o,{L,w,title});
  if(L<=H||w!==W-15)throw Error('dimensions');
  let count=Math.min(5,Math.ceil((L-H)/354)),span=Math.min(1770,L-H);
  const positions=Array.from({length:count+1},(_,j)=>Math.round(j*span/count));
  const cdp=await p.context().newCDPSession(p);
  // Separate reference from the original site. One render for exactly the required area.
  async function reference(id){const bytes=Buffer.from((await cdp.send('Page.captureScreenshot',{captureBeyondViewport:true,fromSurface:true,format:'png',clip:{x:0,y:0,width:w,height:H+span,scale:1}})).data,'base64');save(id,bytes)}
  // Capture all scroll frames BEFORE invoking CDP captureBeyondViewport; it may hide bars.
  for(let z of positions){
   await p.mouse.move(0,0);await p.evaluate(t=>scrollTo({top:t,behavior:'instant'}),z);await p.waitForTimeout(240);
   const state=await p.evaluate(()=>[scrollY,document.scrollingElement.scrollHeight,document.documentElement.clientWidth]);
   o.pos.push(state[0]);(o.states??=[]).push(state);save('i'+(o.pos.length-1),await p.screenshot({timeout:30000}))
  }
  await p.evaluate(()=>scrollTo({top:0,behavior:'instant'}));await p.waitForTimeout(290);o.second=[];
  for(let z of [0,619,1238,span].filter((z,j,a)=>z<=span&&a.indexOf(z)===j).sort((a,b)=>a-b)){
    await p.evaluate(z=>scrollTo({top:z,behavior:'instant'}),z);await p.waitForTimeout(280);
    o.second.push(await p.evaluate(()=>scrollY));save('r'+(o.second.length-1),await p.screenshot({timeout:25000}))
  }
  await p.evaluate(()=>scrollTo({top:0,behavior:'instant'}));
  await reference('before');await p.waitForTimeout(280);await reference('after');
  o.stable=o.hashes.before===o.hashes.after;
  o.positionsMatch=positions.every((z,k)=>z===o.pos[k]);
  if(o.pos.length>=4)o.gap=[0,3,...o.pos.map((_,j)=>j).slice(4)];
 }catch(e){o.error=e.message.split('\n')[0]}
 finally{fs.writeFileSync(P.join(dir,'meta.json'),JSON.stringify(o,null,2));console.log(i+1,o.http,o.L,o.pos,o.stable,o.error||'');await p.close()}
}
(async()=>{let b=await chromium.launch({channel:'chrome',headless:true,ignoreDefaultArgs:['--hide-scrollbars']});
try{let next=0;await Promise.all([1,2,3].map(async()=>{while(next<sources.length){let i=next++;await trial(b,sources[i],i)}}))}finally{await b.close()}})().catch(e=>{console.error(e);process.exitCode=1});