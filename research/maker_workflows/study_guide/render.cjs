const {chromium} = require("playwright");
const fs = require("node:fs");
const path=require("node:path");
const {pathToFileURL}=require("node:url");
(async()=>{
 const prefix=path.resolve(process.argv[2],"FunAtlas-Test-Design");
 const brand=fs.readFileSync("brand/funatlas-wordmark.svg").toString("base64");
 const page=fs.readFileSync(path.join(__dirname,"test-card.html"),"utf8");
 fs.writeFileSync(prefix+".html",page.replace("WORDMARK","data:image/svg+xml;base64,"+brand));
 const browser=await chromium.launch({args:["--disable-webgl","--disable-gpu"]});
 try {
  const ctx=await browser.newContext({offline:true});
  const p=await ctx.newPage();
  const errors=[];
  p.on("request",x=>{if(!/^(data|file):/.test(x.url()))errors.push("external request")});
  p.on("pageerror",e=>errors.push(e.message));
  await p.goto(pathToFileURL(prefix+".html").href);
  for(const width of [360,660,750,1010]){
    await p.setViewportSize({width,height:1220});
    if(await p.evaluate(()=>document.documentElement.scrollWidth>innerWidth))errors.push(width);
  }
  await p.emulateMedia({media:"print"});
  await p.setViewportSize({width:794,height:1123});
  const height=await p.locator("main").evaluate(x=>x.offsetHeight);
  await p.screenshot({path:prefix+".png",fullPage:true});
  const file=await p.pdf({path:prefix+".pdf",preferCSSPageSize:true,printBackground:true});
  const count=file.toString("latin1").match(/\/Type\s*\/Page\b/g).length;
  console.log({errors,height,count});
  if(height>1122||count!==1||errors.length)throw Error("Layout check failed");
 }finally{await browser.close()}
})();
