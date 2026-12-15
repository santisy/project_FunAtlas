/* Use a disposable inbox. A lost response should not create a second vote. */
const assert = require("node:assert/strict");
const path = require("node:path");
const { chromium } = require("playwright");
const [port,dir] = process.argv.slice(2);
const revision=process.argv.includes("--new");
const origin="http://127.0.0.1:"+Number(port);
(async()=>{
  const browser=await chromium.launch({args:["--disable-webgl","--disable-gpu"]});
  const page=await browser.newPage({viewport:{width:1366,height:768}});
  const errors=[],receipts=[],submissions=[];
  page.setDefaultTimeout(13000);
  page.on("pageerror",e=>errors.push(e.message));
  let paid=0;
  page.on("request",req=>{if(req.url().includes("/api/consult"))paid++});
  await page.route("**/feedback",async route=>{
    const r=await route.fetch();
    receipts.push((await r.json()).receipt);
    submissions.push(route.request().postDataJSON().submission);
    if(receipts.length===1)await route.abort();else await route.fulfill({response:r});
  });
  const shot = n=>page.screenshot({path:path.join(dir,(revision?"updated-":"old-")+n+".png")});
  try{
    await page.goto(origin);
    await page.waitForSelector("#panel-A iframe");
    await page.waitForFunction(()=>document.querySelector(".loading").hidden);
    await shot("game");
    await page.click("#tab-B");await page.waitForFunction(()=>document.querySelector(".loading").hidden);
    await page.click("#open");await page.check('input[value="A"]');
    await page.fill("#notes","Disposable UI test run.");
    await page.click("#ballot button");
    await page.waitForFunction(()=>document.getElementById("delivery")?.textContent.startsWith("Saved"));
    assert.equal(receipts.length,2);
    assert.equal(receipts[0],receipts[1]);assert.equal(submissions[0],submissions[1]);
    assert.equal(await page.locator("#retry").count(),0);
    const study=await page.locator(".pane").evaluateAll(nodes=>nodes.map(n=>({
      side:n.dataset.side,
      title:n.querySelector("h2").innerText,
      prompt:n.querySelector(".prompt").textContent,
      calls:n.querySelectorAll("article.call").length,
      previews:n.querySelectorAll("article.preview").length,
      steps:[...n.querySelectorAll("article")].map(a=>a.dataset.step),
      times:[...n.querySelectorAll(".when")].map(e=>e.innerText).filter(s=>s.includes("UTC"))
    })));
    assert.equal(study.length,2);assert.equal(study[0].prompt,study[1].prompt);
    for (const s of study){
      assert(s.previews>=1);
      assert.deepEqual(s.steps,s.steps.map((_,i)=>String(i+1)));
      assert.deepEqual(s.times,[...s.times].sort());
      delete s.steps;delete s.prompt;delete s.times;
    }
    const a=study.find(s=>s.calls>0).side,b=a==="A"?"B":"A";
    assert.equal(study.find(s=>s.side===b).calls,0);
    if(revision){assert.equal(a,"A");assert.equal(study[1].title,"Mossbell Grove");}
    await shot("timelines");
    const panel=id=>page.locator(".pane-"+id);
    await panel(a).getByRole("button",{name:"Calls",exact:true}).click();
    const scroll=async id=>page.locator("#stream-"+id).evaluate(n=>n.scrollTop);
    assert((await scroll(a))>100);assert.equal(await scroll(b),0);
    await panel(b).getByRole("button",{name:"Previews",exact:true}).click();
    await shot("exchange");
    for(const entry of await panel(a).locator("article.call").all()){
      assert(await entry.evaluate(e=>e.offsetWidth<=e.closest(".pane").offsetWidth));
      await entry.locator("summary").filter({hasText:"Original request"}).click();
      assert(await entry.locator(".raw").count()>=2);
    }
    if(revision){
      await panel(a).getByRole("button",{name:"Run report",exact:true}).click();
      await shot("run");
      assert.equal(await panel(b).locator(".play-report").count(),0);
    }
    for(const width of [390,320,768,854,1024,1440]){
      await page.setViewportSize({width,height:width>600?768:800});
      await page.waitForTimeout(120);
      for(const id of ["A","B"]){
        if(width<=660)await page.locator(".mobile-chooser button").nth(id==="A"?0:1).click();
        await panel(id).getByRole("button",{name:"Prompt",exact:true}).click();
        assert(await panel(id).evaluate(e=>e.getBoundingClientRect().left>=0&&e.getBoundingClientRect().right<=innerWidth+1));
        assert(await page.locator("#stream-"+id).evaluate(e=>e.scrollWidth<=e.clientWidth+1&&e.clientHeight>165));
      }
      if(width===390||width===320)await shot("review-"+width);
    }
    await page.reload();await page.click("#open");
    assert((await page.textContent("#delivery")).includes(receipts[0]));
    assert.equal(receipts.length,2);
    await page.click(".discuss");
    await page.waitForSelector("#question");
    await page.waitForFunction(()=>document.getElementById("note").value.includes("Disposable"));
    assert.equal(paid,0);
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({study,revision,errors,lostReceiptRecovered:true,paid}));
  }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1})
