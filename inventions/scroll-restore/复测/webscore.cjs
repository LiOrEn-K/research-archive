// Supplementary check for the browser series. node webscore.cjs rawweb out.csv [repeat] [retry]
const fs=require('fs'),P=require('path'),B=require('./S5b.cjs'),A=require('./S4.cjs'),{PNG}=require('pngjs'),assert=require('assert/strict'),hash=b=>require('crypto').createHash('sha256').update(b).digest('hex');
const [root,out,again,backup]=process.argv.slice(2),rows=[];
function load(d){
 let m=JSON.parse(fs.readFileSync(P.join(d,'meta.json')));if(m.error)return {m};
 const read=n=>{let b=fs.readFileSync(P.join(d,n+'.png'));assert.equal(hash(b),m.hashes[n]);return PNG.sync.read(b)};
 const get=(pos,k)=>pos.map((_,i)=>read(k+i));
 const ims=get(m.pos,'i');return {m,ims,post:read('before'),repeat:m.second?get(m.second,'r'):null}
}
function draw(imgs,z){
 const H=imgs[0].height,w=imgs[0].width-15,im=new PNG({width:w,height:z.at(-1)+H});let end=0;
 for(let i=0;i<z.length;i++){
  assert(z[i]<=end);
  for(let j=z[i];j<end;j++){
   const x=(j-z[i])*(w+15)*4;assert(imgs[i].data.subarray(x,x+4*w).equals(im.data.subarray(j*w*4,(j+1)*w*4)));
  }
  PNG.bitblt(imgs[i],im,0,0,w,H,0,z[i]);end=z[i]+H
 }return im
}
function check(ims,mode){
 let a=mode==='S4'?A:B,t;
 try{t=a.read(ims)}catch(e){return {status:'bar'}}
 const b=t.bars[0][1];if(mode==='anchor'&&b===17)return B.anchor(t.rows,t.tops,b);
 if(mode==='only'){
  const z=[0];for(let i=1;i<t.rows.length;i++){
   let s=B.steps(t.rows[i-1],t.rows[i],32);if(s.length!==1)return {status:'unclear'};z.push(z.at(-1)+s[0])
  }return {status:'pass',ref:z}
 }
 return a.graph(t.rows,t.tops,b)
}
for(const id of fs.readdirSync(root).filter(k=>/^W\d+$/.test(k)).sort()){
 const {m,ims,post}=load(P.join(root,id));let o={id,url:m.url,height:m.L,origins:m.pos.join(':'),S4:'',S5bNoAnchor:'',S5bWithAnchor:'',visual:'',missing:'',largeCapture:'',sameSizeRepeat:'',repeatVsFirstPixelsChanged:'',firstSHA:m.hashes.i0,error:m.error||''};rows.push(o);if(m.error)continue;
 for(let k of ['S4','S5bNoAnchor','S5bWithAnchor','visual']){
  let a;
  if(k==='visual'){
   const r=A.indexRows(ims,m.W-15),z=[0];for(let j=1;j<r.length;j++){let s=A.steps(r[j-1],r[j],32);if(s.length!==1)break;z.push(z.at(-1)+s[0])}
   a=z.length===ims.length?{status:'pass',ref:z}:{status:'unclear'}
  }else a=check(ims,k==='S5bWithAnchor'?'anchor':k);
  o[k]=a.status;
  if(a.status==='pass'){
   const img=draw(ims,a.ref);assert(draw(ims,m.pos).data.equals(img.data));o[k]='ok';o.largeCapture=post.data.equals(img.data)?'same':'different';
  }
 }
 if(ims.length===6&&m.pos[5]-m.pos[2]>m.H){
  o.missing=check([ims[0],ims[1],ims[2],ims[5]],'anchor').status;assert.notEqual(o.missing,'pass')
 }
 if(again&&o.S5bWithAnchor==='ok'&&o.largeCapture==='different'&&fs.existsSync(P.join(again,id,'meta.json'))){
  let t=load(P.join(again,id));if(t.m.error&&backup)t=load(P.join(backup,id));if(t.m.error){o.sameSizeRepeat='unverified';continue}
  const v=draw(t.ims,t.m.pos),b=draw(t.repeat,t.m.second),orig=draw(ims,m.pos);
  o.sameSizeRepeat=v.data.equals(b.data)?'same':'different';let pix=0;
  if(orig.width===v.width&&orig.height===v.height){for(let j=0;j<orig.data.length;j+=4)if(!orig.data.subarray(j,j+4).equals(v.data.subarray(j,j+4)))pix++;o.repeatVsFirstPixelsChanged=pix}
 }
}
const keys=Object.keys(rows[0]);fs.writeFileSync(out,'\ufeff'+[keys,...rows.map(o=>keys.map(k=>'"'+String(o[k]??'').replaceAll('"','""')+'"'))].map(r=>r.join(',')).join('\n'));
for(let k of keys.slice(4,12))console.log(k,rows.map(r=>r[k]).join(' '))