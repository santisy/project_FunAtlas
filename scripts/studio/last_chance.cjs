/* Enumerate legal suffixes from the last move backwards. Never equate a cutoff with a loss. */
"use strict";
const {chromium}=require("playwright");
const fs=require("node:fs");
const assert=require("node:assert/strict");
const {createHash}=require("node:crypto");
const sha=value=>createHash("sha256").update(value).digest("hex");
const spec=JSON.parse(process.argv[2]);
(async()=>{
  const browser=await chromium.launch({args:["--disable-gpu","--disable-webgl"]});
  try{
    const page=await browser.newPage({offline:true,serviceWorkers:"block",reducedMotion:"reduce"});
    const errors=[];
    page.on("pageerror",e=>errors.push(e.message));
    await page.goto("file:///game/index.html?seed="+spec.seed);
    await page.waitForFunction(()=>window.gameQA?.state()?.actions?.length);
    const result={status:"exhausted",checked:0,rows:[],seed:spec.seed,sha256:sha(fs.readFileSync("/game/index.html")),traceHash:spec.traceHash};
    const path=spec.moves.map(s=>s.action);
    const deadline=Date.now()+90000;
    async function state(path){
      const view=await page.evaluate(({seed,path,factory})=>{
        const rules=factory?window[factory](seed):window.gameQA;
        if(!factory)rules.reset(seed);
        for(const id of path)if(!rules.act(id))throw Error("Rejected move "+id);
        const s=rules.state();
        return {phase:s.phase,actions:s.actions,state:JSON.stringify(s)};
      },{seed:spec.seed,path,factory:spec.factory});
      return {phase:view.phase,actions:view.actions,digest:sha(view.state)};
    }
    const end=await state(path);
    assert.equal(end.phase,"lost");
    assert.equal(end.digest,spec.moves.at(-1).after);
    for(let i=path.length-1;i>=0;i--){
      const base=path.slice(0,i),board=await state(base);
      assert.equal(board.digest,spec.moves[i].before);
      assert(board.actions.includes(path[i])&&board.actions.length<=35);
      const starts=board.actions.filter(k=>k!==path[i]);
      const record={step:i+1,played:path[i],alternatives:starts,losses:0,checked:0};
      result.rows.push(record);
      // Later rows have exhausted every continuation after the originally played action.
      const queue=starts.map(k=>[k]);
      let cursor=0;
      while(cursor<queue.length){
        if(result.checked>=spec.budget||Date.now()>=deadline){
          result.status="budget_limit";
          break;
        }
        const suffix=queue[cursor++];
        const view=await state([...base,...suffix]);
        record.checked++;
        result.checked++;
        if(view.phase==="won"){
          result.status="found";
          result.step=i+1;
          result.solution=[...base,...suffix];
          result.endDigest=view.digest;
          break;
        }
        if(view.phase==="lost")record.losses++;
        else{
          assert(view.actions.length>0&&view.actions.length<=35);
          if(base.length+suffix.length>=160){
            result.status="budget_limit";
            break;
          }
          // One queued item beyond capacity is enough to mark a cutoff.
          for(const action of view.actions){
            if(queue.length-cursor>spec.budget-result.checked)break;
            queue.push([...suffix,action]);
          }
        }
      }
      if(result.status!=="exhausted")break;
    }
    assert.deepEqual(errors,[]);
    fs.writeFileSync("/output/search.json",JSON.stringify(result,null,2)+"\n");
  }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
