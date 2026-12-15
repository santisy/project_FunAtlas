/* Replay independent witnesses against the browser's real rules and visible state. */
"use strict";
const {chromium}=require("playwright");
const fs=require("node:fs");
const assert=require("node:assert/strict");
const {createHash}=require("node:crypto");
const file="/output/witnesses.json";
const report=JSON.parse(fs.readFileSync(file));
const hash=value=>createHash("sha256").update(value).digest("hex");
assert.equal(hash(fs.readFileSync("/game/index.html")),report.sha256);
async function verify(page,rows){
  let actions=0;
  for(let i=0;i<rows.length;i+=5){
    const group=rows.slice(i,i+5);
    const results=await page.evaluate(group=>group.map(({seed,path})=>{
      gameQA.reset(seed);
      let first="";
      const phases=[];
      for(const [j,id] of path.entries()){
        const s=gameQA.state();
        if(s.phase==="reward")phases.push(s.stage);
        if(!s.actions.includes(id)||!gameQA.act(id))throw Error("Rejected witness action "+id+" at "+j+" for seed "+seed);
        if(!j)first=JSON.stringify(gameQA.state());
      }
      const s=gameQA.state();
      return {first,won:s.phase==="won"&&s.stage===3&&s.served===6&&s.actions.length===0,drafts:new Set(phases).size};
    }),group);
    for(const [j,row] of results.entries()){
      assert(row.won&&row.drafts===2,"Win witness did not replay");
      if(group[j].after)assert.equal(hash(row.first),group[j].after,"Different first move");
      actions+=group[j].path.length;
    }
  }
  return {wins:rows.length,actions};
}

(async()=>{
  const browser=await chromium.launch({args:["--disable-gpu","--disable-webgl"]});
  const errors=[];
  try{
    const page=await browser.newPage({offline:true,serviceWorkers:"block",reducedMotion:"reduce"});
    page.on("pageerror",e=>errors.push(e.message));
    await page.goto("file:///game/index.html?seed=733");
    await page.waitForFunction(()=>window.gameQA?.state()?.phase==="play");
    const seeds=await verify(page,report.witnesses.filter(w=>w.path));
    const openings=await verify(page,report.options.filter(o=>o.solution.path).map(o=>({...o.solution,after:o.after})));
    report.replayed={seeds,openings};
    assert.deepEqual(errors,[]);
    fs.writeFileSync(file,JSON.stringify(report,null,2)+"\n");
    console.log(report.replayed);
  }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
