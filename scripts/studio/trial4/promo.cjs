/* Record genuine pointer input against an offline, unmodified HTML archive. The
   surrounding window adds captions and a pointer, never game state or outcomes. */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const {pathToFileURL}=require("node:url");
const {chromium}=require("playwright");
const path=require("node:path");
const root=process.argv[2], route=process.argv[3];
const file = name => path.join(root,name);
const local = name => pathToFileURL(file(name)).href;
const allowed = new Set(["study.html","promo.html","wordmark.svg"].map(local));
const size = {width:1600,height:900};

async function record(browser) {
  const context=await browser.newContext({viewport:size,deviceScaleFactor:1,offline:true,
    acceptDownloads:false,serviceWorkers:"block",locale:"en-US"});
  const errors=[];
  await context.route("**/*",request=>{
    const url=request.request().url();
    if (allowed.has(url)||url.startsWith("data:")) return request.continue();
    errors.push("Blocked request outside demo");
    return request.abort();
  });
  const page=await context.newPage();
  page.on("pageerror",e=>errors.push(e.message));
  page.on("requestfailed",r=>errors.push(r.failure().errorText));
  page.setDefaultTimeout(5000);

  // A separate in-game still without captions, a vote or any reveal.
  await page.goto(local("study.html"));
  await page.locator("#next").click();
  await page.locator(".card").first().click();
  await page.locator("#next").click();
  await page.mouse.move(20,100);
  await page.waitForTimeout(500);
  assert.ok(!/FunAtlas|Independent|DeepSeek/i.test(await page.innerText("body")));
  await page.screenshot({path:file("sky-post.png")});

  // A new page starts with a fresh blind assignment and its own mandatory guide.
  await page.close();
  const film=await context.newPage();
  film.on("pageerror",e=>errors.push(e.message));
  film.on("requestfailed",r=>errors.push(r.failure().errorText));
  film.setDefaultTimeout(5000);
  await film.goto(local("promo.html"));
  const ui=film.frameLocator("iframe");
  const item=q=>ui.locator(q);
  await item('[data-guide="1"] #next').waitFor({state:"visible"});
  await film.evaluate(()=>document.fonts.ready);
  await film.waitForTimeout(300);
  const client=await context.newCDPSession(film);
  const frames=[], chapters=[];
  let last=-Infinity;
  client.on("Page.screencastFrame", ({data,sessionId,metadata})=>{
    const stamp=metadata.timestamp;
    if(stamp-last>=.026) {
      const index=String(frames.length).padStart(5,"0");
      fs.writeFileSync(file(index+".jpg"),Buffer.from(data,"base64"));
      frames.push(stamp);
      last=stamp;
    }
    client.send("Page.screencastFrameAck",{sessionId}).catch(()=>{});
  });
  await client.send("Page.startScreencast",{format:"jpeg",quality:97,
    maxWidth:size.width,maxHeight:size.height,everyNthFrame:1});
  for(let i=0; i<60 && !frames.length; i++) await film.waitForTimeout(25);
  assert.ok(frames.length,"No captured frame");
  const hold = ms => film.waitForTimeout(ms);
  const chapter=async (stage,text)=>{
    chapters.push({at:Date.now()/1000,stage,text});
    await film.evaluate(arr=>window.chapter(arr),[stage,text]);
  };
  async function point(target,duration=320) {
    await target.scrollIntoViewIfNeeded();
    const b=await target.boundingBox();
    assert.ok(b && b.width && b.height,"Missing visible target");
    const x=b.x+b.width*.5,y=b.y+b.height*.5;
    await film.evaluate(coords=>window.aim(coords),[x,y,duration]);
    await film.mouse.move(x,y);
    return [x,y];
  }
  async function tap(target,ms=380,duration=320) {
    const [x,y]=await point(target,duration);
    await film.evaluate(coords=>window.pulse(coords),[x,y]);
    await film.mouse.click(x,y,{delay:45});
    await hold(ms);
  }
  async function bring(target) {
    await target.evaluate(e=>e.scrollIntoView({behavior:"smooth",block:"start"}));
    await hold(780);
  }
  const button = (name) => ui.getByRole("button",{name,exact:true});
  const blind=async()=>assert.ok(!/FunAtlas|Independent|DeepSeek/i.test(await item("body").innerText()));
  const endings=[];
  await hold(900);
  for(const game of [0,1]) {
    await blind();
    await tap(item("#next"),game?240:540);
    await tap(item(".card").nth(1),game?260:700);
    await tap(item("#next"),game?200:530);
    assert.equal(await item("body").getAttribute("data-guide"),"0");
    if(game===0) await chapter("01 · Test A","Fly 22 km in five turns. Each card changes the route.");
    for(let n=0;n<6;n++) {
      if(n===2 && !game) {
        await chapter("01 · Test A","Keep one new card for the final three flights.");
        await hold(730);
      }
      await tap(item(".card").nth(+route[n]),game?300:470,game?240:320);
    }
    await item("#result").waitFor({state:"visible"});
    endings.push(await item("#outcome").innerText());
    await hold(650);
    if(!game) await chapter("02 · Test B","Shared illustrations and controls. Try the same card positions.");
    else await chapter("03 · Offline demo vote","The two makers stay hidden until the vote.");
    await tap(item("#continue"),530);
  }
  await blind();
  await tap(item('input[value="tie"]'),350);
  await item("#notes").fill("Demo vote only. No participant feedback.");
  await hold(680);
  await tap(item("#submit-vote"),480);
  await item(".review").waitFor({state:"visible"});
  await chapter("04 · Reveal","Compare two independent makers and their revisions.");
  await hold(1700);
  const linked = item('.columns article:has(.column-title h3:has-text("With FunAtlas"))');
  assert.equal(await linked.count(),1);
  await tap(button("Dialogue"),450);
  await chapter("05 · Dialogue","Read the maker’s question and the answer from FunAtlas.");
  const exchanges = linked.locator(".call:has(.reply)");
  const consultation = exchanges.filter({hasText:"consult_design"}).first();
  await bring(consultation);
  await hold(2350);
  const source = linked.locator("summary").filter({hasText:"Cited evidence"}).first();
  await bring(source);
  await tap(source,320);
  await chapter("05 · Sources","Inspect the cited evidence and its limits.");
  await hold(1750);
  const caution=linked.locator(".post-run").filter({hasText:"What the pilot could see"});
  await chapter("05 · Post-run review","See where the advice overstated what a player sees.");
  await bring(caution);
  await hold(2050);
  await tap(button("Playtests"),450);
  await chapter("06 · Verified replay","Replay the pilot’s choice and inspect the alternatives.");
  const viewer = linked.locator(".trail-review").first();
  const focus = viewer.locator(".focus-step");
  const number=Number(await focus.innerText());
  await bring(viewer);
  await tap(viewer.locator(".step-list button").nth(number===1?1:number-2),640);
  await tap(focus,1020);
  await bring(linked.locator("h4").filter({hasText:"Every option checked"}).first());
  await chapter("06 · Verified replay","Count possible endings. Leave enjoyment to human players.");
  await film.evaluate(()=>{document.querySelector("svg").style.opacity=0;});
  await hold(2250);
  const lastStamp=Date.now()/1000;
  await client.send("Page.stopScreencast");
  assert.deepEqual(errors,[]);
  assert.ok(frames[0] > 0 && lastStamp-frames[0]>20 && lastStamp-frames[0]<60,"Unexpected timing");
  fs.writeFileSync(file("frames.json"),JSON.stringify({
    frames,lastStamp,chapters,endings,checkedStep:number,version:browser.version()
  }));
  await context.close();
}
(async()=>{
  assert.match(route,/^[012]{2}[01][012]{3}$/);
  const browser=await chromium.launch({args:["--disable-gpu","--disable-background-networking"]});
  try {await record(browser);} finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
