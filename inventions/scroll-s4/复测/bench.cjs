'use strict';
const {PNG}=require('pngjs'),fs=require('fs'),P=require('path'),R=require('./core.cjs');
const read=f=>PNG.sync.read(fs.readFileSync(f)),root=P.resolve(process.argv[2]||'capture'),res=[];
function equal(a,b){return a.length===b.length&&a.every((x,i)=>x===b[i])}
function rasterPNG(ims,z,W){
 const H=ims[0].height,img=new PNG({width:W,height:z.at(-1)+H});
 for(let i=0;i<ims.length;i++)PNG.bitblt(ims[i],img,0,0,W,H,0,z[i]);return img
}
const accu=ds=>ds.reduce((z,d)=>(z.push(z.at(-1)+d),z),[0]);
function compute(ims){
 const t=R.read(ims),{rows,tops,W,H}=t,anchors=[true],s=R.solve(rows,tops,anchors),interval=R.solve(rows,tops,anchors,32,2,120000,'pairphase'),pp=s.pairs;
 const methods={};
 if(pp.every(p=>p.all.length))methods.max=accu(pp.map(p=>p.all[0]));
 const est=pp[0].all.length===1&&pp[0].all[0]?pp[0].delta/pp[0].all[0]:null;
 if(est&&methods.max)methods.nearest=accu(pp.map(p=>p.all.reduce((a,b)=>Math.abs(b*est-p.delta)<Math.abs(a*est-p.delta)?b:a)));
 if(pp.every(p=>p.live?.length===1))methods.individual=accu(pp.map(p=>p.live[0]));
 if(interval.status==='pass')methods.scale=interval.ref;
 if(s.status==='pass'){methods.full=s.ref;if(s.paths===1)methods.single=s.ref}
 const b=t.bars[0][1],rev=R.inverse(rows,tops,b),alt=R.inverse(rows,tops,b,32,350000,'independent');
 if(rev.status==='pass'){methods.S2=rev.ref;if(rev.paths===1)methods.unique=rev.ref}
 if(alt.status==='pass')methods.freeD=alt.ref;
 if(rev.pairs?.length&&rev.pairs.every(p=>p.live.length===1)&&!rev.risk.length)methods.local=accu(rev.pairs.map(p=>p.live[0]));
 if(rev.pairs?.length&&rev.pairs.every(p=>p.live.length)&&!rev.risk.length){
  const est=[0];
  for(let i=0;i<rev.pairs.length;i++){
   const target=(tops[i+1]-18+.5)*H/b-est[i];
   est.push(est[i]+rev.pairs[i].live.reduce((x,y)=>Math.abs(x-target)<=Math.abs(y-target)?x:y))
  }
  methods.trackGuess=est;
 }
 return {methods,t,s:rev}
}
for(const d of fs.readdirSync(root).filter(x=>/^T\d+$/.test(x)).sort()){
 let dir=P.join(root,d),ims=Array.from({length:6},(_,i)=>read(P.join(dir,'0'+i+'.png'))),ret;
 try{ret=compute(ims)}catch(e){console.error('reject',d,e.message)}
 // Ground truth is only opened after the decisions above.
 const ref=read(P.join(dir,'truth.png')),meta=JSON.parse(fs.readFileSync(P.join(dir,'spec.json'))),good=meta.kind!=='gap';
 if(good&&!rasterPNG(ims,meta.pos,ref.width).data.equals(ref.data))throw Error('inconsistent reference '+d);
 let o={id:d,kind:meta.kind,tops:ret?.t.tops.join('/'),thumb:ret?.t.bars[0][1],truth:meta.pos.join('/'),status:ret?.s.status||'input',paths:ret?.s.paths,states:ret?.s.states,live:ret?.s.pairs?.map(p=>p.live?.length??0).join('/'),raw:ret?.s.pairs?.map(p=>p.all.length).join('/')};
 for(let m of ['max','nearest','individual','scale','single','full','trackGuess','local','freeD','unique','S2']){
  let x=ret?.methods[m];
  o[m]=!x?'R':good&&rasterPNG(ims,x,ref.width).data.equals(ref.data)?'C':'E'
 }
 res.push(o);
}
for(let k of ['records','periodic','island','gap','all']){
 let a=res.filter(r=>k==='all'||k===r.kind);
 console.log(k,Object.fromEntries(['max','nearest','individual','scale','single','full','trackGuess','local','freeD','unique','S2'].map(m=>[m,['C','E','R'].map(v=>a.filter(r=>r[m]===v).length).join('/')])));}
if(res.length){
 const tbl=[Object.keys(res[0]),...res.map(r=>Object.values(r))].map(r=>r.join(',')).join('\n');
 if(process.argv[3])fs.writeFileSync(process.argv[3],'\ufeff'+tbl);
}
if(res.some(r=>r.S2==='E'))process.exitCode=1;