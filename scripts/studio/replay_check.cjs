/* Exercise every recorded transition and backward seeking in a disposable browser. */
const {chromium} = require("playwright");
const assert=require("node:assert/strict");
const path=require("node:path");
const [port,dir]=process.argv.slice(2);
(async()=>{
  const browser=await chromium.launch({args:["--disable-webgl","--disable-gpu"]});
  const errors=[];
  try{
    const page=await browser.newPage({viewport:{width:1366,height:844}});
    page.setDefaultTimeout(16000);
    page.on("pageerror",e=>errors.push(e.message));
    page.on("console",m=>{if(m.type()==="error")errors.push(m.text().slice(0,200))});
    await page.goto("http://127.0.0.1:"+Number(port)+"/");
    await page.click("#tab-B");await page.waitForFunction(()=>document.querySelector(".loading").hidden);
    await page.click("#open");await page.check('input[value=tie]');await page.click("#ballot button");
    await page.click(".run-link");await page.click(".watch");
    const wait=()=>page.waitForFunction(()=>document.querySelector(".movie .verified").textContent.includes("matched"));
    const range=page.locator(".movie input");
    await wait();
    const n=Number(await range.getAttribute("max"));assert(n>=1);
    for(let i=1;i<=n;i++){
      await page.getByRole("button",{name:"Next move"}).click();await wait();
      if (i===3)await page.screenshot({path:path.join(dir,"verified-run.png")});
    }
    await page.getByRole("button",{name:"Previous move"}).click();await wait();
    await page.setViewportSize({width:390,height:844});
    await range.fill("0");await wait();
    await page.locator(".advance").click();await wait();
    await page.waitForFunction(()=>Number(document.querySelector(".movie input").value)>=2);
    await page.locator(".advance").click();
    await page.screenshot({path:path.join(dir,"mobile-replay.png")});
    await page.locator(".movie-title button").click();
    await page.locator(".movie").waitFor({state:"detached"});
    assert.equal(await page.locator(".movie").count(),0);
    assert.equal(await page.locator("main iframe").count(),2);
    await page.click("#close");await page.click("#tab-A");
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({clicks:n,verified:n,seek:true,controls:true,errors}));
  }catch(e){console.error(errors);throw e}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
