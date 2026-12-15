/* Observe a specific decision in both versions, using the same state and visible buttons. */
"use strict";
const fs=require("node:fs");
const {chromium}=require("playwright");
const assert=require("node:assert/strict");
const plan=JSON.parse(process.argv[2]);

async function read(p){
  return p.evaluate(ids=>{
    const s=gameQA.state();
    const clean=x=>x.innerText.replace(/\s+/g," ").trim();
    const single=ids===null;
    return {
      stage:s.stage,turn:s.turn,plays:s.plays,progress:single?(s.cats??s.orders).map(c=>c.missing):s.progress||s.filled,
      ...(single ? {summary:s.summary,screen:clean(document.body)} : {hint:clean(document.querySelector(".hint"))}),
      choices:Object.fromEntries((ids??s.actions).map(id=>{
        const el=document.querySelector(`button[data-action="${id}"]:enabled`);
        if(!el||!el.offsetWidth)throw Error("Missing "+id);
        return [id,{label:el.getAttribute("aria-label"),text:clean(el)}];
      }))
    };
  }, plan.choices);
}
(async()=>{
  const browser=await chromium.launch({args:["--disable-gpu","--disable-webgl"]});
  const errors=[];
  try{
    const page=await browser.newPage({offline:true,serviceWorkers:"block",reducedMotion:"reduce",viewport:{width:390,height:790},hasTouch:true});
    page.on("pageerror",e=>errors.push(e.message));
    await page.goto("file:///game/index.html?seed=733");
    await page.waitForFunction(()=>window.gameQA?.state()?.phase==="play");
    const act=async id=>{
      const turn=await page.evaluate(()=>gameQA.state().turn);
      await page.locator(`button[data-action="${id}"]:visible`).tap({timeout:3000});
      await page.waitForFunction(t=>gameQA.state().turn>t,turn,{timeout:3000});
    };
    for(const id of plan.path)await act(id);
    const sample=await read(page);
    await page.screenshot({path:"/output/"+plan.tag+".png",animations:"disabled"});
    for(const [key,path] of Object.entries(plan.branches)){
      await page.evaluate(ids=>{
        gameQA.reset(733);
        for(const id of ids)if(!gameQA.act(id))throw Error("failed reset");
      },plan.path);
      const {results,...initial}=sample;
      assert.deepEqual(await read(page),initial);
      for(const id of path)await act(id);
      sample.results??={};
      sample.results[key]=await page.evaluate(()=>{
        const s=gameQA.state();
        return {plays:s.plays,phase:s.phase,progress:s.progress||s.filled,ladle:s.ladle,served:s.served};
      });
    }
    assert.deepEqual(errors,[]);
    fs.writeFileSync("/output/"+plan.tag+".json",JSON.stringify(sample));
  }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
