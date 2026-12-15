'use strict';
// Replay from PNG, WITHOUT launching Chrome. Requires Node.js + pngjs.
const fs=require('fs'),P=require('path'),{PNG}=require('pngjs'),assert=require('assert/strict'),B=require('./S5b.cjs'),A=require('./S4.cjs'),hash=b=>require('crypto').createHash('sha256').update(b).digest('hex');
const root=process.argv[2]||P.join(__dirname,'记录');
const rows=[];
function check(f,q,ref){
 if(q.status!=='pass')return q.status;
 const w=ref.width,H=f[0].height;
 assert.equal(q.ref[0],0);assert.equal(q.ref.at(-1)+H,ref.height);
 for(let i=0;i<f.length;i++){
   let r=q.ref[i];assert(r>=0&&r<=ref.height-H);
   if(i)assert(r>=q.ref[i-1]&&r<=q.ref[i-1]+H-32);
   for(let j=0;j<H;j++){
    let s=j*(w+15)*4,x=(j+r)*w*4;
    if(!f[i].data.subarray(s,s+w*4).equals(ref.data.subarray(x,x+w*4)))throw Error('raster mismatch')
   }
 }
 return 'ok'
}
for(const id of fs.readdirSync(root).filter(v=>/^[EVH]\d\d[DLAB]?$/.test(v)).sort()){
 const dir=P.join(root,id),{result:s,hashes,pos}=JSON.parse(fs.readFileSync(P.join(dir,'meta.json')));assert.equal(id,s.id);
 const read=n=>{let b=fs.readFileSync(P.join(dir,n+'.png'));assert.equal(hash(b),hashes[n]);return PNG.sync.read(b)};
 const f=Array.from({length:6},(_,i)=>read('i'+i)),t=B.read(f),g=B.graph(t.rows,t.tops,t.bars[0][1]),x=A.read(f),orig=A.graph(x.rows,x.tops,x.bars[0][1]);
 let strategy='direct',out=g,old=orig;
 if(t.bars[0][1]===17){strategy='anchor';out=B.anchor(t.rows,t.tops,17)}
 if(g.status==='ambiguous'){
  const zone=B.target(g,t);
  if(zone){strategy='same';out=B.extra(g,f,read('one'));assert.equal(zone.lo+':'+zone.hi,s.zoneY)}
  else if(B.robustPlan(g)){const v=read('change');assert.equal(v.height,B.robustPlan(g).h);strategy='resize';out=B.guard(g,f.at(-1),v)}
  else strategy='noPlan'
 }
 if(A.robustPlan(orig))old=A.guard(orig,f.at(-1),read('S4'));
 let ctl=[f[0],f[1],f[2],f[5]],u=B.read(ctl),neg=u.bars[0][1]===17?B.anchor(u.rows,u.tops,17):B.graph(u.rows,u.tops,u.bars[0][1]);
 assert.notEqual(neg.status,'pass');
 // Only now open independent reference and use origins for testing.
 const ref=read('ref');assert.equal(check(f,{status:'pass',ref:pos},ref),'ok');assert(pos[5]-pos[2]>s.H);
 const final=check(f,out,ref);assert.equal(final,s.zoneY?s.one:s.base==='ambiguous'?s.change:s.anchor);
 assert.equal(check(f,old,ref),s.S4);
 const simple=g.status!=='ambiguous'?s.anchor:s.multi.split(':').filter(x=>Number(x)>1).length===1?s.mid:s.change;
 const o={id,kind:s.kind,method:strategy,S5b:final,S4:s.S4,missing:neg.status,unique:s.unique,greedy:s.greedy,base:s.base,anchor:s.anchor,mid:s.mid,change:s.change,simple,plus120:s.plus120,fixed1038:s.fixed1038,large:s.large,S4heightWithNewCheck:s.S4checked,mixedPlus3:id[0]==='V'?(s.zoneY?s.one:s.jitter):'',suggestedZone:s.zoneY,firstActual:s.oneY,resizeTarget:s.changeH,sourceSHA256:s.sha};
 rows.push(o)
}
assert.equal(rows.length,122);
for(let v of [false,true]){
 const z=rows.filter(r=>r.id.startsWith('V')===v);
 const cols=['S5b','S4','unique','greedy','base','anchor','mid','change','simple','plus120','fixed1038','large','S4heightWithNewCheck','mixedPlus3'];
 console.log(z.length,Object.fromEntries(cols.filter(k=>z.some(o=>!!o[k])).map(k=>[k,z.filter(o=>o[k]==='ok').length])));
 assert.equal(z.filter(r=>r.S5b==='ok').length,v?29:59)
}
if(process.argv[3]){const keys=Object.keys(rows[0]);fs.writeFileSync(process.argv[3],'\ufeff'+[keys.join(','),...rows.map(r=>keys.map(k=>r[k]??'').join(','))].join('\n'))}