"use strict";
const {run,zpl}=require("./engine.js"),fs=require("fs");
const ins=JSON.parse(fs.readFileSync(0,"utf-8"));
process.stdout.write(JSON.stringify(ins.map(a=>{
 const z=run(a);
 return [z.w,z.row,z.status,z.row?zpl(z.row).split(",").at(-1).slice(0,z.W/4):null,z.why||""]
})));