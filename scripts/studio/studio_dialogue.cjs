/* Opt-in live UI test. It creates a clean tab and never visits a ballot endpoint. */
"use strict";
const fs=require("node:fs");
const assert=require("node:assert/strict");
const [mode,target,engine="chromium"]=process.argv.slice(2);
if(mode!=="--live"||!target||fs.existsSync(target))throw Error("Specify --live and a new output path.");
const port=Number(process.argv[5]??8866);
assert(Number.isInteger(port)&&port>=1&&port<=65535);
const site="http://127.0.0.1:"+port+"/";
const sample={
  brief:"My roguelike deckbuilder shows three rewards. One paid reroll is available. A choice commits the card immediately.",
  observation:"A single player took 17 seconds at the first reward and described the screen as stressful.",
  questions:[
    "Should I offer a free reroll or preview how each reward affects the deck? Give two plausible explanations for that pause and identify what the patch evidence can actually support.",
    "The same player now takes 20 seconds even with the full preview, names each card correctly, and says they enjoy planning. A reroll would cost their only coin for the next shop. What do you change about your recommendation and what would you observe instead of time?"
  ]
};
(async()=>{
  const browser=await require("playwright")[engine].launch();
  const log={engine,version:browser.version(),sample,turns:[],errors:[]};
  try{
    const p=await browser.newPage({serviceWorkers:"block",reducedMotion:"reduce"});
    p.setDefaultTimeout(30000);
    p.on("pageerror",e=>log.errors.push(e.message.slice(0,160)));
    await p.route("**/*",r=>{
      const req=r.request(),url=req.url();
      if(url.startsWith("data:")||(url.startsWith(site)&&url!==site+"feedback"))return r.continue();
      log.errors.push("Unexpected outbound request");
      return r.abort();
    });
    await p.goto(site+"studio");
    await p.locator("#coverage").filter({hasText:"1,244"}).waitFor();
    await p.locator("[data-tab=data]").click();
    await p.locator("#passages").click();
    await p.locator("#kind").selectOption("change");
    await p.locator("#query").fill("reroll reward");
    await p.locator("#find button").click();
    const pin=p.locator("#detail button.pin").first();
    await pin.waitFor();
    log.pinned=await pin.getAttribute("data-pin");
    await pin.click();
    await p.locator("[data-tab=engine]").click();
    await p.locator("#brief").fill(sample.brief);
    await p.locator("#note").fill(sample.observation);
    for(const [i,q] of sample.questions.entries()){
      await p.locator("#question").fill(q);
      const response=p.waitForResponse(site+"api/consult",{timeout:75000});
      await p.locator("#send").click();
      const reply=await response;
      const sent=reply.request().postDataJSON(),body=await reply.json();
      assert.equal(reply.status(),200,body.error||"Consultation failed");
      assert.equal(sent.history.length,i);
      assert.deepEqual(sent.pins,[log.pinned]);
      assert.equal(sent.observation,i?"":sample.observation);
      assert.equal(body.turn,i+1);
      assert(body.retrieved.includes(log.pinned));
      assert(body.receipts.some(r=>r.stage==="understand")&&body.receipts.some(r=>r.stage==="answer"));
      assert(body.receipts.every(r=>r.model==="deepseek-flash"));
      if(i)assert(body.revision&&body.answer!==log.turns[0].answer);
      const answer=p.locator("#thread article.turn > .prose").nth(i);
      await answer.waitFor();
      assert.equal(await answer.textContent(),body.answer);
      if(body.transfer_questions){
        assert.equal(await p.locator("#thread article.turn").nth(i).locator(".transfer").count(),body.references.length);
        assert(body.references.every(r=>r.connection.trim().endsWith("?")));
      }
      log.turns.push(body);
      console.log("Verified",engine,body.turn,body.status,body.sources.map(r=>r.key));
    }
    await p.reload();
    await p.locator("#thread article.turn").nth(1).waitFor();
    assert.equal(await p.locator("#thread article.turn").count(),2);
    assert.deepEqual(log.errors,[]);
    log.restored=2;
  }finally{
    await browser.close();
    fs.writeFileSync(target,JSON.stringify(log,null,2)+"\n",{flag:"wx"});
  }
})().catch(e=>{console.error(e);process.exitCode=1});
