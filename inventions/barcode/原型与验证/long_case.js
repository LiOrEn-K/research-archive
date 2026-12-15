"use strict";
// 长编号消融：计算前向搜索工作量及原型实际缓存的状态数。只计数，不报告跨平台耗时。
const fs=require("fs"),path=require("path"),vm=require("vm"),assert=require("assert");
process.chdir(__dirname);
const ref=require("./engine.js"),ctx={count:0};
const src=fs.readFileSync("engine.js","utf8");
assert(src.split("memo.set(key,m)").length===2);
vm.runInNewContext(src.replace("memo.set(key,m)","globalThis.count++;memo.set(key,m)"),ctx);
const text="0123456789012345678901234567",N=text.length,x=25,W=736,p=2;
function check(bad){
 const a=ref.run({text,x,W,p,bad});ctx.count=0;
 assert(JSON.stringify(ctx.run({text,x,W,p,bad}))===JSON.stringify(a));
 const ok=Array.from({length:N+3},(_,j)=>ref.MOD.map(row=>bad.every(k=>{
  let h=Math.floor((k-x)/p)-11*j;
  return h<0||h>=row.length||row[h]==='0'
 })));
 let nodes=0,checks=0,found=false;
 // 已知停止符可用；用与工具相同的起始、边顺序、码位余量剪枝。前向参考在末端才选校验。
 function dfs(i,j,s,h){
  nodes++;
  if(i===N||j===N){
    if(i!==N||j!==N)return false;
    checks++;return ok[N+1][h]
  }
  if((N-j)*2<N-i||N-j>(N-i)*2)return false;
  for(const z of [s,...(s===2?[1,0]:[2])]){
    if(i===0&&z!==s)continue;
    let k=i+(z===2?2:1);
    if(k>N)continue;
    let q=j,res=h;
    if(z!==s){q++;if(!ok[q][101-z])continue;res+=q*(101-z)}
    let v=z===2?+text.slice(i,k):16+Number(text[i]);
    if(++q>N||!ok[q][v])continue;
    if(dfs(k,q,z,(res+q*v)%103))return true;
  }
  return false
 }
 if(ok[N+2][106])for(const s of [1,0,2])if(ok[0][103+s]&&dfs(0,0,s,s)){found=true;break}
 assert.equal(found,!!a.row);
 return {坏列:bad,判定:a.status,前向递归调用:nodes,前向完整路径校验次数:checks,逆推新缓存状态数:ctx.count};
}
const cases=[[],[651],[669],[673,681],[101,315],[663]];
const result={编号:text,W,x,p,范围:"只比较工程工作量，不代表运行时间或最优性。前向逐分支在首个解停止，未做记忆化。逆推按实际新增的状态缓存条目计数，两种计数单位不同。",对照:cases.map(check)};
console.log(result.对照);fs.writeFileSync("验证记录/长编号对照.json",JSON.stringify(result,null,2));