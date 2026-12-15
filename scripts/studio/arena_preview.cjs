/* Shared preview for the two authors, always in an offline, disposable browser. */
const {chromium}=require("playwright");
const spec=JSON.parse(process.argv[2]);
const fs=require("node:fs");
(async()=>{
 const browser=await chromium.launch({args:["--disable-gpu","--disable-webgl","--disable-background-networking"]});
 try{
  const {width,height,seed=733,actions=[]}=spec;
  const page=await browser.newPage({viewport:{width,height},hasTouch:width<650,offline:true,serviceWorkers:"block"});
  const errors=[];
  page.on("pageerror",e=>errors.push(e.message.slice(0,200)));
  page.on("console",m=>{if(m.type()==="error")errors.push(m.text().slice(0,200))});
  await page.goto("file:///game/index.html?seed="+seed,{timeout:8000});
  const result=await page.evaluate(moves=>{
    const applied=moves.map(id=>window.gameQA?.act(id));
    return {applied,state:window.gameQA?.state()};
  },actions);
  await page.waitForTimeout(850);
  const dims=await page.evaluate(()=>({
    width:document.documentElement.scrollWidth,height:document.documentElement.scrollHeight,
    visibleActions:[...document.querySelectorAll("button[data-action]:enabled")].filter(b=>b.offsetWidth>0).map(b=>b.dataset.action)
  }));
  fs.writeFileSync("/output/summary.json",JSON.stringify({result,dims,errors:errors.slice(0,5)}).slice(0,4500));
  await page.screenshot({path:"/output/view.jpg",type:"jpeg",quality:86,timeout:6000});
 } finally {await browser.close()}
})().catch(()=>{process.exitCode=1});
