/* Run against a disposable loopback studio. Use --live only for explicit paid smoke tests. */
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const path = require("node:path");
const [port, dir] = process.argv.slice(2);
const live = process.argv.includes("--live");
const host = "http://127.0.0.1:" + Number(port);
const errors = [];
(async () => {
  const browser = await chromium.launch({args:["--disable-gpu","--disable-webgl"]});
  try {
    const page = await browser.newPage({viewport:{width:1366,height:768}});
    page.setDefaultTimeout(12000);
    page.on("pageerror", e=>errors.push(e.message));
    page.on("console", msg=>{if (msg.type()==="error") errors.push(msg.text().slice(0,160));});
    page.on("request", req=>{if(!req.url().startsWith(host) && !req.url().startsWith("data:"))errors.push("external request");});
    let calls = 0;
    page.on("request", req=>{ if(req.url().endsWith("/api/consult"))calls++; });
    async function shot(name){
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false,name);
      await page.screenshot({path:path.join(dir,name+".png")});
    }
    const tab = name => page.click('[data-tab="'+name+'"]');
    await page.goto(host+"/studio");
    await page.waitForSelector("#scope div",{state:"attached"});
    assert.match(await page.textContent("#coverage"),/1,244/);
    await shot("desk");
    await tab("data");
    await page.waitForSelector("#list button");
    await page.click("#next");
    await page.waitForFunction(()=>document.querySelector("#range").innerText.startsWith("11"));
    await page.fill("#query","Slay the Spire");
    await page.click("#find button");
    await page.waitForSelector("#detail .note");
    await page.waitForFunction(()=>document.querySelector("#detail h2").innerText==="Slay the Spire");
    await page.click("#detail summary");
    await shot("library");
    await page.locator("#detail [data-pin]").first().click();
    await page.click("#passages");
    await page.fill("#query","play a specific card");
    await page.selectOption("#kind","change");
    await page.waitForSelector("#detail .note");
    assert.equal(await page.locator("#detail .badge").first().textContent(),"Developer change");
    await page.click("#toEngine");
    await page.waitForSelector("#pins button");
    await page.fill("#brief","A deckbuilder with five cards in the opening hand.");
    await page.fill("#question","How can I warn the player that ending the turn will waste an unused free move?");
    assert.equal(calls,0);
    if(live){
      await page.click("#send");
      await page.waitForSelector(".turn .prose",{timeout:90000});
      await page.fill("#question","My players use only a gamepad. There is no pointer. Does that change your advice?");
      await page.click("#send");
      await page.waitForSelector(".turn .revision",{timeout:90000});
      assert.equal(calls,2);
      await shot("answers");
      await page.reload();
      await page.waitForSelector(".turn .revision");
      assert.equal(calls,2);
    }
    await tab("play");
    await page.waitForSelector(".banner");
    await shot("play");
    for(const width of [390,320,768,854]){
      await page.setViewportSize({width,height:width===320?640:844});
      for(const name of ["play","data","engine"]){
        await tab(name);
        await shot(name+"-"+width);
      }
    }
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({calls,widths:[1366,390,320,768,854],errors,flows:["titles","evidence","pin","settings","playtest"]}));
  }finally{await browser.close()}
})().catch(e=>{console.error(errors,e);process.exitCode=1})
