'use strict';
const {PNG}=require('pngjs'),fs=require('fs'),P=require('path'),R=require('./core.cjs');
const read=f=>PNG.sync.read(fs.readFileSync(f)),root=P.resolve(process.argv[2]||'capture'),res=[];
function equal(a,b){return a.length===b.length&&a.every((x,i)=>x===b[i])}
function rasterPNG(ims,z,W){
 const H=ims[0].height,img=new PNG({width:W,height:z.at(-1)+H});
 for(let i=0;i<ims.length;i++)PNG.bitblt(ims[i],img,0,0,W,H,0,z[i]);return img
}
const accu=ds=>ds.reduce((z,d)=>(z.push(z.at(-1)+d),z),[0]);
const tests=['fixed','largest','scale','pos','smart','S4'];
for(const d of fs.readdirSync(root).filter(x=>/^T\d+$/.test(x)).sort()){
 const dir=P.join(root,d),imgs=Array.from({length:6},(_,i)=>read(P.join(dir,'0'+i+'.png'))),t=R.read(imgs),g=R.graph(t.rows,t.tops,t.bars[0][1]);
 let z={id:d,base:g.status,alts:g.classes?.length,states:g.witnesses?.length,plan:R.plan(g)?.h,S4h:R.robustPlan(g)?.h,bar:t.tops.join('/')},out={};
 for(const k of tests){
  const file=P.join(dir,k+'.png');
  if(g.status!=='ambiguous'||(k==='S4'&&!z.S4h)||(k==='smart'&&!z.plan)){out[k]=g;out[k+'0']=g;continue}
  const img=read(file);
  if(k==='S4'&&z.S4h!==img.height)throw Error('bad height');if(k==='smart'&&z.plan!==img.height)throw Error(d+' different plan');
  out[k+'0']=R.probe(g,imgs.at(-1),img);
  out[k]=R.guard(g,imgs.at(-1),img)
 }
 const ref=read(P.join(dir,'truth.png')),m=JSON.parse(fs.readFileSync(P.join(dir,'spec.json')));
 z.kind=m.kind;
 if(ref.width!==t.W||ref.height!==m.end)throw Error('ref size');
 if(m.kind!=='gap'&&!rasterPNG(imgs,m.pos,t.W).data.equals(ref.data))throw Error('truth changed');
 for(const [k,q] of Object.entries(out)){
  z[k]=q.status;
  if(q.status==='pass'&&(m.kind==='gap'||!rasterPNG(imgs,q.ref,t.W).data.equals(ref.data)))throw Error(d+': error, method '+k)
 }
 res.push(z)
}
console.log(root,res.length,'baseline',res.filter(r=>r.base==='pass').length,'gap',res.filter(r=>r.base==='gap').length)
for(const k of tests)console.log(k,...[k,k+'0'].map(m=>res.filter(r=>r[m]==='pass').length),'| drift',res.filter(r=>r[k]==='drift').length);
if(process.argv[3])fs.writeFileSync(process.argv[3],'\ufeff'+[Object.keys(res[0]),...res.map(o=>Object.keys(res[0]).map(k=>o[k]))].map(row=>row.join(',')).join('\n'))
