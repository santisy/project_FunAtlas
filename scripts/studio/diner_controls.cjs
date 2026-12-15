/* Check the rendered game independently of the maker's tests. No external access. */
"use strict";
const {chromium} = require("playwright");
const fs = require("node:fs");
const assert = require("node:assert/strict");
const {createHash} = require("node:crypto");
const hash = b => createHash("sha256").update(b).digest("hex");
const report={sha256:hash(fs.readFileSync("/game/index.html")),problems:[],scenarios:[]};
const bad = problem => { if(report.problems.length < 30) report.problems.push(String(problem).slice(0,300)); };
const current = p => p.evaluate(()=>window.gameQA.state());
const ready = p => p.evaluate(async()=>{await document.fonts.ready; await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));});

function inspect() {
  const s=window.gameQA.state();
  const visible=b=>b?.checkVisibility({visibilityProperty:true,opacityProperty:true})&&b.offsetWidth>0;
  const rect=b=>b.getBoundingClientRect();
  const text=q=>document.querySelector(q)?.innerText.replace(/\s+/g," ").trim()||"";
  const buttons=[...document.querySelectorAll("button:enabled")].filter(visible);
  const errors=[];
  const expect=(test,reason)=>{if(!test)errors.push(reason);};
  const overlaps=(a,b)=>{
    if(!visible(a)||!visible(b))return false;
    const x=rect(a),y=rect(b);
    return Math.min(x.bottom,y.bottom)-Math.max(x.top,y.top)>3 &&
      Math.min(x.right,y.right)-Math.max(x.left,y.left)>3;
  };
  const named=buttons.filter(b=>b.dataset.action);
  expect(JSON.stringify(named.map(b=>b.dataset.action).sort())===JSON.stringify([...s.actions].sort()),"UI and API disagree about available actions");
  expect(document.documentElement.scrollWidth<=innerWidth+1,"Horizontal overflow");
  expect(document.documentElement.scrollHeight<=innerHeight+1,"Vertical overflow");
  for(const b of named){
    const {x,y,width:w,height:h}=rect(b);
    const name=b.dataset.action;
    expect(x>=-2&&y>=-2&&x+w<=innerWidth+2&&y+h<=innerHeight+2,name+" outside view");
    expect(w>=23.5&&h>=23.5,name+" small action "+Math.round(w)+"×"+Math.round(h));
    expect(b.contains(document.elementFromPoint(x+w/2,y+h/2)),name+" obscured");
    expect(b.getAttribute("aria-label")?.length>6,name+" inaccessible action");
  }
  if(s.phase==="play"){
    const heading=document.querySelector("header h1");
    const goal=document.querySelector(".goal"),shift=document.querySelector("#shift,.shift");
    for(const item of document.querySelectorAll("#shift,header nav,header .tools,.goal")) {
      expect(!overlaps(heading,item),"Title overlaps "+(item.id||item.className));
    }
    if(shift&&!goal.contains(shift))expect(!overlaps(goal,shift),"Goal overlaps shift number");
    expect(!/undefined|NaN|\[object Object\]/.test(document.body.innerText),"Missing text value");
    expect(text("#shift,.shift").toLowerCase().includes("shift "+s.stage),"Wrong shift counter");
    expect(text(".goal").toLowerCase().includes(s.plays+" play"),"Wrong play allowance");
    const back=document.querySelector("#deck,[data-ui=deck]");
    expect(visible(back)&&back.innerText.includes(String(s.drawCount??s.deck.length)),"Wrong deck counter");
    if(s.progress){
      const orders=[...document.querySelectorAll(".order")];
      expect(orders.length===2&&orders.every((el,i)=>el.querySelectorAll(".step.done").length===s.progress[i]),"Wrong ingredient progress");
      expect(document.querySelectorAll(".flames i:not(.spent)").length===s.plays,"Flame count differs from text");
    }else{
      const badges=[...document.querySelectorAll(".ticketTop .badge")];
      expect(badges.length===2&&badges.every((el,i)=>s.filled[i].length===4?/served/i.test(el.textContent):parseInt(el.textContent,10)===s.filled[i].length),"Wrong order counter");
      for(const id in s.previews){
        const b=named.find(b=>b.dataset.action===id);
        const card=s.previews[id],self=card.gains[card.side].length,other=card.gains[1-card.side].length;
        const shared=b?.closest(".card")?.querySelector(".ribbon.side");
        expect(b?.querySelector("strong")?.textContent==="+"+self,"Wrong recipient preview on "+id);
        if(other)expect(shared?.innerText.includes("+1"),"Missing share on "+id);
        else expect(!shared?.innerText.includes("+1"),"Spurious share on "+id);
        expect(card.count===self+other,"Mismatched serving total on "+id);
      }
    }
  }
  return {errors,phase:s.phase,stage:s.stage,actions:named.length};
}

async function screen(page,index) {
  await ready(page);
  const result=await page.evaluate(inspect);
  for(const e of result.errors) bad([page.viewportSize().width,index,result.phase,result.stage,e].join(" · "));
  if(result.errors.length&&report.problems.length<=5)await page.screenshot({path:`/output/issue-${page.viewportSize().width}-${index}.png`});
  return result;
}

async function extras(p){
  const s=await current(p);
  const click=q=>p.locator(q).filter({visible:true}).first().click();
  for(const button of ["#help,[data-ui=help]","#deck,[data-ui=deck]","#restart,[data-ui=restart]"]){
    await click(button);
    assert.equal(await p.locator('[role=dialog]:visible,dialog:visible').count(),1,"Modal did not open");
    await p.keyboard.press("Escape");
    await p.waitForFunction(()=>!document.querySelector("dialog[open], [role=dialog]:not([hidden])") ||
      !document.querySelector("dialog[open], [role=dialog]:not([hidden])").getClientRects().length);
    assert.deepEqual(await current(p),s);
  }
  const audio="#audio,[data-ui=sound]";
  const start=await p.locator(audio).getAttribute("aria-label");
  await click(audio);
  assert.notEqual(await p.locator(audio).getAttribute("aria-label"),start);
  await click(audio);
  assert.equal(await p.locator(audio).getAttribute("aria-label"),start);
  assert.deepEqual(await current(p),s);
  const move=async id=>{
    await click(`[data-action="${id}"]`);
    await ready(p);
  };
  if(s.actions.includes("refresh")){
    await move("refresh");
    assert(!(await current(p)).actions.includes("refresh"));
    await screen(p,"refresh");
    await move("undo");
    const restored=await current(p);
    assert.deepEqual(restored.hand,s.hand);
    assert(restored.actions.includes("refresh"));
    await p.evaluate(()=>gameQA.reset(733));
  }
  await move(s.actions[0]);
  const t=await current(p);
  assert.notDeepEqual(t.hand,s.hand);
  await screen(p,"move");
  await move("undo");
  const undo=await current(p);
  assert.deepEqual(undo.hand,s.hand);
  assert.deepEqual(undo.filled||undo.progress,s.filled||s.progress);
  await screen(p,"undo");
  await click("#restart,[data-ui=restart]");
  await click("#chosen,[data-ui=retry], [data-ui=same]");
  assert.deepEqual(await current(p),s);
  await click("#restart,[data-ui=restart]");
  await click("#new,[data-ui=new]");
  const changed=await current(p);
  assert.notDeepEqual(changed,s);
  await p.evaluate(()=>gameQA.reset(734));
  assert.deepEqual(changed,await current(p));
  return "help, deck, cancel, audio, refresh, undo, restart, new seed";
}

async function test(browser,w,h,paths) {
  const p=await browser.newPage({viewport:{width:w,height:h},offline:true,serviceWorkers:"block",hasTouch:w<700,reducedMotion:"reduce"});
  p.setDefaultTimeout(4000);
  p.on("pageerror",bad);
  p.on("console",m=>{if(m.type()==="error")bad(m.text());});
  p.on("request",r=>{if(!r.url().startsWith("file:///game/"))bad("Network request");});
  try{
    await p.goto("file:///game/index.html?seed=733");
    await p.waitForFunction(()=>window.gameQA?.state()?.phase==="play");
    if(fs.existsSync("/output/handheld.css")){
      const css=fs.readFileSync("/output/handheld.css","utf8");
      await p.addStyleTag({content:css});
      report.displayStyle=hash(css);
    }
    await p.addStyleTag({content:"*,*::before,*::after{animation-duration:0s!important;transition:none!important;animation-delay:0s!important}"});
    const scenario={width:w,height:h,states:0};
    report.scenarios.push(scenario);
    await screen(p,"start");
    if(w===1366||w===320)scenario.controls=await extras(p);
    for(const [name,route] of Object.entries(paths)){
      await p.evaluate(seed=>gameQA.reset(seed),route.seed);
      for(const [i,id] of route.actions.entries()){
        assert.ok(await p.evaluate(id=>gameQA.act(id),id),"Unplayable sequence");
        const view=await screen(p,name+"-"+(i+1));scenario.states++;
        if(view.phase==="reward"&&view.actions<2)bad("No real draft choice");
      }
      const end=await current(p);
      assert.equal(end.phase,name==="win"?"won":"lost");
      await p.locator("#again:visible,[data-ui=retry]:visible,[data-ui=same]:visible").first().click();
      assert.equal((await current(p)).phase,"play");
    }
  }catch(e){bad(w+"px "+e.message);await p.screenshot({path:`/output/error-${w}.png`});}
  finally{await p.close();}
}

(async()=>{
  const paths=fs.existsSync("/game/paths.json")?JSON.parse(fs.readFileSync("/game/paths.json")):{};
  const browser=await chromium.launch({args:["--disable-gpu","--disable-webgl"]});
  try{
    for(const [w,h] of [[320,585],[1366,710],[390,790],[768,936],[1024,650],[1280,630],[1440,844],[375,610],[844,368]]){
      await test(browser,w,h,paths);
    }
  }finally{
    await browser.close();
    fs.writeFileSync("/output/controls.json",JSON.stringify(report,null,2)+"\n");
  }
})().catch(e=>{console.error(e);process.exitCode=1;});
