'use strict';
// Source files are the original test label columns from UCI HAR 1.0, not resynthesized.
const fs=require('fs'),P=require('path'),{pathToFileURL}=require('url'),assert=require('assert/strict'),{PNG}=require('pngjs'),hash=b=>require('crypto').createHash('sha256').update(b).digest('hex'),{chromium}=require('playwright'),A=require('./S4.cjs'),B=require('./S5.cjs');
const base=process.argv[2],root=process.argv[3],W=406;
if(!base||!root||fs.existsSync(root))throw Error('node har.cjs source_folder new_empty_output');
const docs=['subject_test','y_test'].map((s,i)=>{
 let data=fs.readFileSync(P.join(base,s+'.txt'));assert.equal(hash(data),['63b8c577f4a85431c06bd87f6384608c90a9f72f05c7956dd21255dc63515c07','2a94cb53ca46b956c1b2aebd4a09a72badd8a8e9ea9cdfe9f31b3306a08666bb'][i]);let a=data.toString().match(/[^\n]*\n|[^\n]+$/g);assert.equal(a.length,2947);return a
});
fs.mkdirSync(root,{recursive:true});
const limits=docs[0].map((line,j)=>j===0||line.trim()!==docs[0][j-1].trim()?j:-1).filter(j=>j>=0).concat(2947);
const specs=[];
for(let i=0;i<2;i++){
 for(let H of [768,1180])specs.push({i,start:0,end:2947,H,type:'whole'});
 for(let j=0;j<7;j++)for(let H of [680,784,904])specs.push({i,start:limits[j],end:limits[j+3],H,type:'subset'});
}
async function gen(p,id,spec){
 const {H,i,start,end}=spec,dir=P.join(root,'H'+String(id+1).padStart(2,'0'));fs.mkdirSync(dir);
 const f=P.join(dir,'view.txt');fs.writeFileSync(f,docs[i].slice(start,end).join(''));
 await p.setViewportSize({width:W,height:H});await p.goto(pathToFileURL(P.resolve(f)).href);await p.evaluate(()=>document.fonts.ready);
 const L=await p.evaluate(()=>document.scrollingElement.scrollHeight);
 let pos=[0];for(let v of [.48,.51,.56,.52,.53])pos.push(pos.at(-1)+Math.round(v*H));
 const meta={...spec,W,L,version:p.context().browser().version(),pos,extra:{},hashes:{}};
 const save=(n,d)=>{meta.hashes[n]=hash(d);fs.writeFileSync(P.join(dir,n+'.png'),d);return PNG.sync.read(d)};
 const scroll=z=>p.evaluate(async x=>{scrollTo(0,x);await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));return scrollY},z);
 const frames=[];
 for(let j=0;j<6;j++){assert.equal(await scroll(pos[j]),pos[j]);frames.push(save('i'+j,await p.screenshot()))}
 const a=A.read(frames),g=A.graph(a.rows,a.tops,a.bars[0][1]);meta.initial=g.status;
 if(g.status==='ambiguous'){
  const p4=A.robustPlan(g)?.h,p5=B.robustPlan(g)?.h,choices={add32:H+32,add120:H+120,max:Math.min(1120,H+360),old:p4,adaptive:p5};
  let cache={};for(let [k,h] of Object.entries(choices)){
   if(!h||H===h)continue;
   if(!cache[h]){
    await p.setViewportSize({width:W,height:h});let real=await p.evaluate(()=>[scrollY,document.scrollingElement.scrollHeight]);
    assert.deepEqual(real,[pos[5],L]);cache[h]=await p.screenshot();
    await p.setViewportSize({width:W,height:H})
   }
   save(k,cache[h]);meta.extra[k]=h
  }
  // Strong same-height control: retake at the exact midpoint of the last two origins.
  const middle=Math.round((pos[4]+pos[5])/2);assert.equal(await scroll(middle),middle);
  save('bridge',await p.screenshot());meta.midpoint=middle;
 }
 await scroll(0);
 const sess=await p.context().newCDPSession(p);
 const raw=await sess.send('Page.captureScreenshot',{captureBeyondViewport:true,fromSurface:true,format:'png',clip:{x:0,y:0,width:W-15,height:H+pos.at(-1),scale:1}});
 save('ref',Buffer.from(raw.data,'base64'));await sess.detach();
 fs.writeFileSync(P.join(dir,'meta.json'),JSON.stringify(meta));console.log(id+1,H,L,meta.initial,meta.extra.adaptive||'-')
}
(async()=>{const b=await chromium.launch({channel:'chrome',headless:true,ignoreDefaultArgs:['--hide-scrollbars']});
try{let next=0;await Promise.all([1,2].map(async()=>{while(next<specs.length){let j=next++;const p=await b.newPage({deviceScaleFactor:1});try{await gen(p,j,specs[j])}finally{await p.close()}}}))}finally{await b.close()}})().catch(e=>{console.error(e);process.exitCode=1})