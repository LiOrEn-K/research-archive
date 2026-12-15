'use strict';
const R=require('./core.cjs'),assert=require('node:assert/strict');
function snap(H,z,L=900,period=2){
 const W=31,T=H-36,B=Math.round(H*T/L),s=18+(z?Math.max(1,Math.floor(z*(T-B)/(L-H))):0);
 const data=new Uint8ClampedArray(W*H*4);
 for(let i=0;i<H;i++)for(let x=0;x<W;x++){
  const c=x<16?(z+i)%period:(i>=s&&i<s+B?110:249);
  data.set([c,c,c,255],(i*W+x)*4)
 }
 return {width:W,height:H,data}
}
function solve(list,cap){const a=R.read(list);return R.graph(a.rows,a.tops,a.bars[0][1],32,cap)}
const a=snap(240,0),b=snap(240,65),q=snap(434,63);
let g=solve([a,b]);
assert.equal(g.status,'ambiguous');assert.equal(R.plan(g).h,434);
const r=R.probe(g,b,q),v=R.guard(g,b,q);
assert.deepEqual(r.ref,[0,63]);assert.equal(v.status,'drift');assert.equal(R.robustPlan(g),null);
console.log('true offset=65, adversarial offset=63, old=',r.ref[1],'S4=',v.status);
assert.equal(solve([a,a]).status,'pass');
assert.equal(solve([a,b],1).status,'budget');
assert.equal(solve([a,snap(240,289)]).status,'gap');
assert.equal(solve([a,snap(240,72,900,127)]).status,'inconsistent');
let n=0,pass=0,gap=0,bad=0;
for(const L of [900,1234,1555])for(const W of [2,5,47])for(let j=0;j<=265;j++){
 let A=snap(240,0,L,W),B=snap(240,j,L,W);
 let g=solve([A,B]);n++;
 if(g.status==='pass'){pass++;if(g.ref[1]!==j||j>208)bad++}
 if(j>208){gap++;assert.equal(g.status,'gap')}
}
assert.equal(bad,0);console.log({n,pass,gap,bad});
function brute(rows,tops,B,m){
 // Direct enumeration of all true integer positions and document lengths, not the production inverse.
 const H=rows[0].length,F=H-36-B,ends=new Set(),ds=new Set();
 let possibleGap=false;
 for(let L=H+1;L<=Math.ceil(H*(H-36)/(B-1));L++){
  if(Math.round(H*(H-36)/L)!==B)continue;
  const allowed=tops.map(()=>[]);
  for(let z=0;z<=L-H;z++){
   const p=z?18+Math.max(1,Math.floor(z*F/(L-H))):18;
   tops.forEach((t,i)=>{if(t===p)allowed[i].push(z)})
  }
  function go(j,p,pix,flag,z){
   if(j===tops.length){if(flag)possibleGap=true;else{ends.add(pix.join());ds.add(z.join())}return}
   for(let t of allowed[j]){
    if(t<p)continue;
    const d=t-p,skip=d>H-m;
    if(!skip&&rows[j-1].slice(d).some((v,l)=>v!==rows[j][l]))continue;
    go(j+1,t,pix.concat(rows[j].slice(H-d)),flag||skip,z.concat(t))
   }
  }
  go(1,0,rows[0],false,[0])
 }
 return {possibleGap,ends,paths:ds.size}
}
let cnt=0,ok=0,multi=0;
for(const L of [250,277,341])for(const pat of [2,4,17,71])for(const a of [0,3,21,40,61,104])for(const b of [0,3,43,68,95]){
 const H=120,F=H-36,B=Math.round(H*F/L),pos=[0,a,a+b];if(a+b>L-H)continue;
 const rows=pos.map(t=>Array.from({length:H},(_,i)=>(i+t)%pat));
 const tops=pos.map(t=>t?18+Math.max(1,Math.floor(t*(F-B)/(L-H))):18);
 const o=brute(rows,tops,B,32),c=R.graph(rows,tops,B);cnt++;
 if(c.status==='pass'){
  ok++;assert(!o.possibleGap&&o.ends.size===1&&o.ends.has(R.raster(rows,c.ref).join()));if(o.paths>1)multi++
 }
}
console.log('brute validation',{cnt,ok,multi});