/* Vote only against the short-lived server created by diner_check.py. */
"use strict";
const fs = require("node:fs/promises");
const assert = require("node:assert/strict");
const {createHash}=require("node:crypto");
const [port,out,name,offline]=process.argv.slice(2);
const origin="http://127.0.0.1:"+port;
const single=process.argv[6]==="single";
const sha=s=>createHash("sha256").update(s).digest("hex");
const report={engine:name,errors:[],views:[],exports:[]};
const state=frame=>frame.evaluate(()=>window.gameQA.state());

async function capture(p,tag){
  const file=out+"/"+name+"-"+tag+".png";
  await p.screenshot({path:file,animations:"disabled",timeout:9000});
}
async function ballots(p,selector){
  const download=p.waitForEvent("download");
  await p.locator(selector).click();
  const file=await download;
  const item=JSON.parse(await fs.readFile(await file.path(),"utf8"));
  await file.delete();
  return item;
}

async function movie(p,b,run){
  await b.click();
  const root=p.locator(".movie");
  const expect=async()=>{
    await root.locator(".verified").filter({hasText:"State matched"}).waitFor({timeout:8000});
  };
  await expect();
  const range=root.locator("input[type=range]");
  const count=Number(await range.getAttribute("max"));
  assert.equal(count,run.clicks);
  for(let n=1;n<=count;n++){
    await root.getByRole("button",{name:"Next move"}).click();
    await expect();
    assert.equal(await range.inputValue(),String(n));
  }
  await root.getByRole("button",{name:"Previous move"}).click();
  await expect();
  assert.equal(await range.inputValue(),String(count-1));
  await root.locator(".movie-title button").click();
  await root.waitFor({state:"detached"});
  return count;
}

// Exercise Studio's recovery path with recorded replies in a new, disposable tab.
async function restoredConsultation(p) {
  const read=async key=>JSON.parse(await fs.readFile("docs/v03/diner/"+key+"-final.json","utf8"));
  const opening=await read("opening"), dialogue=await read("studio");
  for(const thread of [
    opening.map(({request,response})=>({...request,reply:response})),
    dialogue.turns.map((reply,i)=>({question:dialogue.sample.questions[i],reply}))
  ]){
    await p.evaluate(thread=>{
      sessionStorage.removeItem("funatlas.activeReport");
      sessionStorage.setItem("funatlas.design",JSON.stringify({thread,pins:[],brief:"",note:"",draft:""}));
    },thread);
    await p.reload();
    const last=p.locator("#thread article.turn").nth(1);
    await last.waitFor();
    assert.equal(await last.locator(".prose").last().textContent(),thread[1].reply.answer);
    if(thread[1].reply.payment){
      const measures=await last.locator(".measure").allTextContents();
      assert.equal(measures.length,2);
      assert.match(measures[0],/146 of 252/);
      assert.match(measures[1],/3 → 2 → 0/);
      assert.match(measures[1],/Spending 1 energy elsewhere/);
      await last.locator(".measure").last().scrollIntoViewIfNeeded();
      // WebKit injects a stylesheet during Playwright screenshots. Inspect real DOM bounds
      // on this strict-CSP page instead. Every console error remains a failure.
      const visible=await last.locator(".measure").last().evaluate(node=>{
        const r=node.getBoundingClientRect();
        return r.top>=-1&&r.bottom<=innerHeight+1&&r.width>100&&r.height>20;
      });
      assert(visible);
    }else{
      const statements=await p.locator(".turn .quote").allTextContents();
      assert.deepEqual(statements,thread.flatMap(e=>e.reply.sources.map(r=>r.statement)));
      assert.equal(await p.locator(".turn .transfer").count(),statements.length);
    }
    assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2));
  }
}

// Use visible controls only. Read the public snapshots to prove the preview spent no moves.
async function tour(p,frame,tag,touch,choice){
  const click=el=>touch?el.tap():el.click();
  const saved=await state(frame);
  const check=async (step,count)=>{
    await frame.locator(`#lesson[data-step="${step}"]`).waitFor();
    const geometry=await frame.evaluate(()=>{
      const box=document.querySelector(".lesson-panel");
      const panel=box.getBoundingClientRect();
      const rings=[...document.querySelectorAll(".lesson-ring")].map(r=>r.getBoundingClientRect());
      return {count:rings.length, overflow:Math.max(box.scrollHeight-box.clientHeight,box.scrollWidth-box.clientWidth),
        clear:rings.every(r=>r.width>20&&r.height>20&&(r.right<=panel.left||r.left>=panel.right||r.bottom<=panel.top||r.top>=panel.bottom))};
    });
    assert.equal(geometry.count,count);
    assert(geometry.clear&&geometry.overflow<=2,JSON.stringify({tag,step,geometry}));
    assert.deepEqual(await state(frame),saved);
  };
  const preview=async i=>{
    await check(3,1);
    const view=await frame.locator(".lesson-panel").evaluate(panel=>({
      title:panel.querySelector(".lesson-heading").textContent,
      meal:panel.querySelector(".lesson-text").textContent,
      note:panel.querySelector(".lesson-note").textContent,
      rows:[...panel.querySelectorAll(".lesson-preview tr")].map(row=>
        [row.querySelector("th").textContent,...[...row.querySelectorAll("td")].map(cell=>
          [cell.querySelector("b").textContent,cell.querySelector("span:last-child").textContent])])
    }));
    const card=saved.cards[i], next=(i+1)%saved.cards.length;
    const [miso,nori]=saved.spoon?card.serves:[saved.names[card.miso],saved.names[card.nori]];
    assert.equal(view.title,"If you tap card "+(i+1));
    assert.equal(view.meal,"Miso gets "+miso.toLowerCase()+". Nori gets "+nori.toLowerCase()+".");
    if(saved.plays===1){
      assert.deepEqual(view.rows,[]);
      assert.equal(view.note,"This is your last play.");
      return;
    }
    const start=saved.spoon?card.food:miso, end=saved.spoon||nori;
    const left=String(i+1), right=saved.spoon?"Spoon":String(next+1);
    assert.deepEqual(view.rows,[["Before",[left,start],[right,end]],["After",[left,end],[right,start]]]);
    assert(view.note.includes(end.toLowerCase()));
    return view.rows[1].slice(1).map(entry=>entry[1]);
  };
  await check(1,2);
  await click(frame.locator(".lesson-next"));
  await check(2,4);
  assert.equal(await frame.locator(".lesson-target").count(),4);
  await click(frame.locator(".lesson-target").nth(choice));
  await preview(choice);
  await click(frame.locator(".lesson-back"));
  await check(2,4);
  await click(frame.locator(".lesson-next"));
  const after=await preview(0);
  await click(frame.locator(".lesson-next"));
  await frame.locator("#lesson").waitFor({state:"detached"});
  assert.deepEqual(await state(frame),saved);
  return after;
}

async function verify(browser,options) {
  const {width,height,offlineMode=false,choice,full=false,drop=false}=options;
  const p=await browser.newPage({viewport:{width,height},hasTouch:width<750,deviceScaleFactor:1,serviceWorkers:"block",acceptDownloads:true,reducedMotion:"reduce"});
  p.setDefaultTimeout(name==="webkit"?15000:8000);
  const errors=report.errors;
  const details={width,height,offline:offlineMode,replay:[],posts:0,images:0};
  report.views.push(details);
  p.on("pageerror",e=>errors.push(e.message.slice(0,200)));
  p.on("console",m=>{if(m.type()==="error")errors.push(m.text().slice(0,203));});
  const submissions=[];
  const tag=(offlineMode?"offline-":"")+width;
  await p.route("**/*",async route=>{
    const req=route.request(),url=req.url();
    if(url.startsWith("data:")||url.startsWith("blob:")||(offlineMode&&url===offline))return route.continue();
    if(offlineMode||!url.startsWith(origin+"/")){
      errors.push("Blocked external request "+url.slice(0,95));return route.abort();
    }
    if(url===origin+"/api/consult"){
      errors.push("Unexpected live model call");
      return route.abort();
    }
    if(url.startsWith(origin+"/art/"))details.images++;
    if(url===origin+"/feedback"){
      const body=req.postDataJSON();
      submissions.push(body);
      details.posts++;
    }
    return route.continue();
  });
  const locate=async letter=>{
    const frame=await (await p.locator("#panel-"+letter+" iframe").elementHandle()).contentFrame();
    await frame.waitForFunction(()=>window.gameQA?.state()?.phase==="play");
    return frame;
  };
  try{
    const started=Date.now();
    await p.goto(offlineMode?offline:origin+"/",{waitUntil:"domcontentloaded"});
    await p.locator(".loading").waitFor({state:"hidden"});
    const a=await locate("A"), b=await locate("B");
    details.bothReadyMs=Date.now()-started;
    console.log(name,tag,"ready",details.bothReadyMs);
    assert.equal(details.images,offlineMode?0:3);
    assert.equal(await p.locator("#mapping").isVisible(),false);
    assert(!/DeepSeek|Connected|With FunAtlas/i.test(await p.locator("body").innerText()));
    if(!single)for(const game of [a,b]){
      const initial=await state(game);
      await game.evaluate(()=>gameQA.reset(733));
      assert.deepEqual(await state(game),initial);
    }
    assert.notDeepEqual((await state(a)).actions,(await state(b)).actions);
    const forecasts={};
    if(single){
      const visible=await p.evaluate(()=>{
        const controls=[...document.querySelectorAll("header button")].map(el=>el.getBoundingClientRect());
        return controls.length===5 && controls.every((r,i)=>r.width>30&&r.left>=0&&r.right<=innerWidth+1&&
          !controls.slice(i+1).some(b=>b.x<r.right&&b.right>r.left));
      });
      assert(visible,"Missing or overlapping toolbar controls");
      await capture(p,tag+"-guide-A");
      forecasts.A=await tour(p,a,tag+"-A",width<750,3);
    }
    await capture(p,tag+"-A");
    const opened=Date.now();
    await p.locator("#open").click();
    await p.locator("#first:visible").waitFor();
    details.openMs=Date.now()-opened;
    console.log(name,tag,"dialog",details.openMs);
    assert.equal(await p.locator("#ballot").isVisible(),false);
    await p.locator("#close").click();
    const play=async frame=>{
      const s=await state(frame);
      const move=frame.locator(`button[data-action="${s.actions[0]}"]:enabled:visible`).first();
      if(width<750)await move.tap();else await move.click();
      await frame.waitForFunction(turn=>gameQA.state().turn!==turn,s.turn);
      const t=await state(frame);
      assert.notDeepEqual(s,t);
      assert.equal(t.plays,s.plays-1);
      assert.equal(await frame.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2),true);
      assert.equal(await frame.evaluate(()=>document.documentElement.scrollHeight<=innerHeight+2),true);
      return t;
    };
    let advancedA=await play(a);
    await p.locator("#tab-B").click();
    if(single){
      await capture(p,tag+"-guide-B");
      forecasts.B=await tour(p,b,tag+"-B",width<750,3);
    }
    await capture(p,tag+"-B");
    let advancedB=await play(b);
    await p.locator("#tab-A").click();
    assert.deepEqual(await state(a),advancedA);
    assert.deepEqual(await state(b),advancedB);
    if(single){
      for(const [id,actual] of [["A",advancedA],["B",advancedB]]){
        const shown=actual.spoon?[actual.cards[0].food,actual.spoon]:actual.row.slice(0,2).map(key=>actual.names[key]);
        assert.deepEqual(forecasts[id],shown);
      }
      details.menuPreviewsMatched=true;
      for(const [id,f,other] of [["A",a,b],["B",b,a]]) {
        await p.locator("#tab-"+id).click();
        const untouched=await state(other);
        await p.locator("#help").click();
        await tour(p,f,tag+"-mid-"+id,width<750,1);
        await p.locator("#restart").click();
        await f.waitForFunction(()=>window.gameQA.state().turn===1);
        assert.equal((await state(f)).plays,5);
        assert.deepEqual(await state(other),untouched);
        assert.deepEqual(await play(f),id==="A"?advancedA:advancedB);
      }
      details.guides=["A","B"];
      details.restartIsolated=true;
      await p.locator("#tab-A").click();
      // The ballot must work without finishing either hand.
      await p.locator("#open").click();
      await p.locator("#ballot:visible").waitFor();
      await p.locator("#close").click();
      details.rounds=[];
      const finish=async (frame,id)=>{
        let s=await state(frame);
        while(s.phase==="play"){
          assert(s.turn<=6 && s.stage===1);
          if(s.plays===1){
            await p.locator("#help").click();
            await tour(p,frame,tag+"-last-"+id,width<750,2);
          }
          s=await play(frame);
        }
        assert(["won","lost"].includes(s.phase) && !s.actions.length);
        assert(s.stage===1 && s.turn>=5 && s.turn<=7);
        const end=frame.getByRole("button",{name:"Replay",exact:true});
        await end.waitFor({state:"visible"});
        assert.equal(await frame.getByRole("button").filter({hasText:/next|continue/i}).count(),0);
        assert(await p.locator("#open").isEnabled());
        details.rounds.push({id,actions:s.turn-1,outcome:s.phase});
        await capture(p,tag+"-end-"+id);
        return s;
      };
      advancedA=await finish(a,"A");
      await p.locator("#tab-B").click();
      assert.deepEqual(await state(b),advancedB);
      advancedB=await finish(b,"B");
      await p.locator("#tab-A").click();
      assert.deepEqual(await state(a),advancedA);
      await p.locator("#help").click();
      await a.locator("#lesson").waitFor();
      await a.locator(".lesson-skip").click();
      assert.deepEqual(await state(a),advancedA);
      assert.deepEqual(await state(b),advancedB);
      details.helpAfterEnd=true;
      if(!choice){
        await a.getByRole("button",{name:"Replay",exact:true}).click();
        assert.equal((await state(a)).turn,1);
        assert.deepEqual(await state(b),advancedB);
        details.replayReset=true;
      }
    }
    if(!choice)return;
    await p.locator("#open").click();
    assert(await p.locator("#ballot button").isDisabled());
    await p.locator(`label:has(input[value="${choice}"])`).click();
    await p.locator("#notes").fill("Fixture only. <em>Untrusted text</em>");
    await p.locator("#ballot button").click();
    await p.locator(".review[open] .pane-A").waitFor();
    if(!offlineMode)await p.locator("#delivery").filter({hasText:/Saved · [a-f0-9]{16}/}).waitFor({timeout:14000});
    assert.equal(details.posts,offlineMode?0:drop?2:1);
    if(drop)assert.deepEqual(submissions[0],submissions[1]);
    assert.equal(await p.locator(".chosen em").count(),0);
    await capture(p,tag+"-decision");
    const choiceData=await ballots(p,"#download");
    assert.equal(choiceData.experiment,"FunAtlas Midnight Noodle Club"+(single?" · One Round":""));
    if(!offlineMode)report.exports.push(choiceData);
    const evidence=await ballots(p,"#evidence-download");
    const prompts=[];
    const letters=["A","B"];
    const first=p.locator(".pane-A .stream");
    const second=p.locator(".pane-B .stream");
    if(width>=900){
      await first.evaluate(el=>{el.scrollTop=el.scrollHeight;});
      assert.equal(await second.evaluate(el=>el.scrollTop),0);
    }
    for(const [i,letter] of letters.entries()){
      const record=evidence.tests[letter];
      const linked=choiceData.builds[letter].funatlas;
      assert.equal(record.played.sha256,record.sha256);
      const pane=p.locator(".pane-"+letter);
      if(width<=730)await p.locator(".mobile-chooser button").nth(i).click();
      const tab=key=>pane.locator(`[data-tab="${key}"]`).click();
      await tab("brief");
      const raw=await pane.locator(".raw.prompt").allTextContents();
      assert.deepEqual(raw,[evidence.prompt,evidence.reviewPrompt]);
      prompts.push(raw);
      await tab("all");
      const total=await pane.locator(".exchange").count();
      assert.equal(total,record.calls.length);
      const steps=await pane.locator(".event").evaluateAll(items=>items.map(el=>Number(el.dataset.step)));
      assert.deepEqual(steps,steps.map((_,j)=>j+1));
      const scrolled=await pane.locator(".stream").evaluate(el=>{
        el.scrollTop=el.scrollHeight;
        return [el.scrollTop,el.scrollWidth-el.clientWidth];
      });
      assert(scrolled[0]>0&&scrolled[1]<=2,JSON.stringify(scrolled));
      await tab("checks");
      assert(await pane.locator(".event.checks:visible").count());
      if(linked){
        await tab("advice");
        const questions=record.calls.filter(c=>c.success&&c.tool==="consult_design");
        assert(questions.length>=3);
        assert.equal(await pane.locator(".advice:visible").count(),questions.length);
        assert.equal(await pane.locator(".advice .answer").first().textContent(),questions[0].reply.structuredContent.answer);
        await capture(p,tag+"-advice");
        await tab("run");
        if(single){
          const fact=record.decisionCheck;
          assert(fact.conflict && fact.choices.length===4);
          assert.equal(await pane.locator(".decision-check:visible").textContent(),fact.summary);
          assert.equal(await pane.locator(".original-review:visible").count(),0);
          const history=pane.locator("summary",{hasText:"Original model feedback"});
          await history.click();
          assert.equal(await pane.locator(".original-review .answer").textContent(),record.playthrough.critique.answer);
          await history.click();
          details.reviewChecked=true;
        }
        const buttons=pane.locator(".watch");
        assert.equal(await buttons.count(),2);
        if(full){
          for(const [j,run] of [record.draftRun,record.playthrough].entries()){
            details.replay.push(await movie(p,buttons.nth(j),run));
          }
          if(record.alternative)details.replay.push(await movie(p,pane.locator(".alternative"),record.alternative));
        }
      }else{
        assert.equal(total,0);
        assert.equal(await pane.locator(".watch").count(),0);
      }
      await tab("design");
    }
    assert.deepEqual(prompts[0],prompts[1]);
    assert.deepEqual(await state(a),advancedA);
    assert.deepEqual(await state(b),advancedB);
    if(offlineMode)return;
    const receipt=await p.locator("#delivery").textContent();
    await p.reload();
    await p.locator(".loading").waitFor({state:"hidden"});
    if(single)for(const id of ["A","B"])assert.equal(await (await locate(id)).locator("#lesson").count(),0);
    await p.locator("#open").click();
    await p.locator(".review[open] .pane-A").waitFor();
    assert.equal(await p.locator("#delivery").textContent(),receipt);
    assert.equal(details.posts,drop?2:1);
    await p.locator(".discuss").click();
    await p.waitForURL(origin+"/studio");
    await p.locator("#coverage").filter({hasText:"1,244"}).waitFor();
    await p.waitForFunction(()=>document.querySelector("#note").value.includes("Fixture only"));
    const prepared=await p.locator("#question").inputValue();
    const supported=letters.find(id=>choiceData.builds[id].funatlas);
    assert(prepared.includes("only played Test "+supported));
    for(const id of letters)assert(prepared.includes(evidence.tests[id].mechanic));
    const other=evidence.tests[supported].alternative;
    if(single){
      assert(prepared.includes(evidence.tests[supported].decisionCheck.summary));
      assert(!prepared.includes("only legal option"));
      assert.equal(await p.locator("#thread article.turn").count(),0);
      details.excludedDisputedAdvice=true;
    }
    if(other)assert(prepared.includes("at move "+other.step));
    else assert.equal(evidence.tests[supported].playthrough.outcome,"won");
    assert(!submissions.some(s=>s.pair!==evidence.pair));
    await restoredConsultation(p);
    details.restored=["opening-final","studio-final"];
  }catch(e){
    console.error("Screen",tag,"Errors",errors.slice(0,3));
    await capture(p,tag+"-failed").catch(()=>{});
    throw e;
  }finally{
    await p.close();
    await fs.writeFile(out+"/"+name+".json",JSON.stringify(report,null,2)+"\n");
  }
}

(async()=>{
  const browser=await require("playwright")[name].launch();
  report.version=browser.version();
  try{
    for(const v of [
      {width:1366,height:768,choice:"A",drop:true,full:true},
      {width:390,height:844,choice:"neither"},
      {width:320,height:640},
      {width:1280,height:720,offlineMode:true,choice:"tie",full:true}
    ])await verify(browser,v);
    assert.deepEqual(report.errors,[]);
    console.log(name,report.views.map(v=>[v.width,v.bothReadyMs,v.replay]));
  }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
