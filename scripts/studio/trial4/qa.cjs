/* Launched only by qa.py, with the test server's ephemeral local port and a blank inbox. */
"use strict";
const fs = require("node:fs/promises");
const assert = require("node:assert/strict");
const {createHash} = require("node:crypto");
const [port, engine, file, output, trace, paths] = process.argv.slice(2);
const origin = "http://127.0.0.1:" + port;
const allowed = ["/", "/feedback", ...JSON.parse(paths)].map(p => origin+p);
const sizes = [[320,585],[360,640],[375,667],[390,790],[768,1024],[844,340],[1366,710],[1440,900]];
const proof = {engine, viewports: sizes, checks: 0, states: 0, stateHashes: {},
  routes: [], online: [], offline: [], errors: []};
const state = p => p.evaluate(() => window.gameQA.state());
const all = (p,q) => p.locator(q);
const click = (p,q) => all(p,q).click();
const frame = (p,w,h) => p.setViewportSize({width:w,height:h});
const capture = (p,name) => p.screenshot({path: output+"/"+engine+"-"+name+".png",animations:"disabled"});
const tab = (p,n) => click(p, '[data-slot="'+n+'"]');
const close = p => click(p,".dismiss");
const study = (p,index) => { return all(p, ".study").nth(index).click(); };

async function page(browser, local) {
  const p = await browser.newPage({viewport:{width:1366,height:710},acceptDownloads:true,
    reducedMotion:"reduce",serviceWorkers:"block",hasTouch:true,offline:local});
  p.setDefaultTimeout(10000);
  p.on("pageerror", err => proof.errors.push(err.message));
  p.on("console", m => { if (m.type() === "error") proof.errors.push(m.text().slice(0,250)); });
  p.on("requestfailed",r => proof.errors.push(r.failure().errorText));
  await p.route("**/*", async route => {
    const url = route.request().url();
    if (url === file || url.startsWith("data:") || url.startsWith("blob:") ||
        (!local && allowed.includes(url))) return route.continue();
    proof.errors.push("External request blocked");
    return route.abort();
  });
  await p.goto(local ? file : origin+"/");
  await p.waitForFunction(() => document.body.dataset.guide === "1");
  await p.evaluate(() => document.fonts.ready);
  return p;
}

async function layout(p,label) {
  const problems = await p.evaluate(() => {
    const issues = [], dialog = document.querySelector("dialog");
    const rect = el => el.getBoundingClientRect();
    const active = el => rect(el).width && rect(el).height;
    const name = el => el.id || el.className || el.nodeName;
    const overlap = (a,b) => a && b && active(a) && active(b) && rect(b).left < rect(a).right-1 &&
      rect(a).left < rect(b).right-1 && rect(b).top < rect(a).bottom-1 && rect(a).top < rect(b).bottom-1;
    if (document.documentElement.scrollWidth > innerWidth+1) issues.push("horizontal overflow");
    const root = dialog.open ? dialog : document;
    const selector = dialog.open ?
      ".dialog-heading,.chapters,.column-title,.reading,.review-tools,.dismiss,.columns,.round,#finish-test" :
      "header button,h1,.stat,#manifest,#last,#delivery,.card,.name,.changes,.note,.footline,.prompt p,.instruction button,.ticket-actions button";
    for (const node of root.querySelectorAll(selector)) {
      if (!active(node)) continue;
      const r = rect(node);
      if (r.x < -1 || r.y < -1 || r.right > innerWidth+1 || r.bottom > innerHeight+1) {
        issues.push(name(node)+" offscreen "+[r.left,r.top,r.right,r.bottom].map(Math.round));
      }
      if (node.scrollWidth > node.clientWidth+1 || (!node.matches(".reading") &&
          node.scrollHeight > node.clientHeight+1)) issues.push(name(node)+" content overflow");
      if (node.matches("button:enabled")) {
        const target = document.elementFromPoint(r.x+r.width/2, r.y+r.height/2);
        if (!node.contains(target)) issues.push("obscured "+name(node));
      }
      if (node.matches(".card")) {
        for (const child of node.children) {
          const c = rect(child);
          if (c.left<r.left-1 || c.right>r.right+1 || c.top<r.top-1 || c.bottom>r.bottom+1)
            issues.push("outside card "+name(child));
        }
      }
    }
    if (!dialog.open) {
      for (const [a,b] of [["#last","#delivery"],["h1","#studies"],["#studies","nav"],["#vote",".tools"],
        [".card:first-child",".card:nth-child(2)"],[".card:nth-child(2)",".card:nth-child(3)"]]) {
        if (overlap(document.querySelector(a),document.querySelector(b))) issues.push(a+" overlaps "+b);
      }
    }
    return issues;
  });
  if(problems.length) await capture(p,"failed-layout");
  assert.deepEqual(problems,[],label+" at "+JSON.stringify(p.viewportSize())+": "+problems.join(", "));
  proof.checks++;
}

async function teach(p,resize=false) {
  assert.equal(await p.getAttribute("body","data-guide"),"1");
  const before = await state(p);
  assert.equal(await p.evaluate(() => window.gameQA.act("pick1")), false);
  for (let i=1; i<=3; i++) {
    assert.equal(await p.textContent(".guide .current"), String(i));
    if (resize) {
      for (const [w,h] of sizes) {
        await frame(p,w,h);
        await layout(p,"guide "+i);
        if (i===1 && [390,1366].includes(w)) await capture(p,"lesson-"+w);
        if (i>1 && w===320) await capture(p,"lesson-step-"+i);
      }
      await frame(p,1366,710);
    }
    if (i===2) await all(p,".card").first().tap();
    else await click(p,"#next");
    assert.deepEqual(await state(p),before);
  }
  assert.equal(await p.getAttribute("body","data-guide"),"0");
}

async function move(p,i,method="mouse") {
  const before = await state(p);
  assert.ok(before.actions.includes("pick"+(+i+1)));
  if(method==="keyboard") await p.keyboard.press(String(+i+1));
  else if(method==="touch") await all(p,".card").nth(+i).tap();
  else await all(p,".card").nth(+i).click();
  const after = await state(p);
  assert.equal(after.path,before.path+i);
  assert.equal(after.km,before.km+before.hand[i].distance);
  assert.equal(after.fuel,before.fuel+before.hand[i].change);
  assert.equal(+await p.textContent("#km"),after.km);
  assert.equal(+await p.textContent("#fuel"),after.fuel);
  assert.equal(+await p.textContent("#left"),after.left);
  if(before.phase==="reward") {
    assert.equal(after.left,before.left);
    assert.ok(after.hand.some(h => h.name===before.hand[i].name));
  }
}

async function unfinished(p) {
  await click(p,"#vote");
  assert.equal(await p.textContent("#dialog-name"),"Finish both tests to vote");
  assert.equal(await all(p,"#submit-vote,.review,.ballot").count(),0);
  assert.equal(await all(p,".round").count(),2);
}

async function preview(p,n,index) {
  await unfinished(p);
  await close(p);
  for(let arm=0; arm<2; arm++) {
    await tab(p,arm);
    await teach(p,n===0 && index===0 && arm===0);
    assert.ok(!/DeepSeek|FunAtlas|Independent|pilot report/i.test(await p.innerText("body")));
    assert.equal(await all(p,".columns,.change-pair,.advice,.draft-replay,.route-picker,.post-run").count(),0);
    if(!arm) {
      await move(p,0);
      const prior = await state(p);
      await tab(p,1);
      assert.equal((await state(p)).path,"");
      await tab(p,0);
      assert.deepEqual(await state(p),prior);
      await click(p,"#restart");
      assert.equal((await state(p)).path,"");
    }
    for (let step=0;step<6;step++) {
      const button = '[data-slot="'+arm+'"]';
      assert.equal(await p.getAttribute(button,"data-done"),"false");
      assert.equal((await p.textContent(button+" .count")).trim(),step+"/6");
      if (step===1 || step===5) {
        await unfinished(p);
        assert.equal(await p.textContent("#finish-test"),"Resume Test "+(arm ? "B" : "A")+" →");
        await click(p,"#finish-test");
        assert.equal((await state(p)).path.length,step);
      }
      if(n===0) {
        for (const [w,h] of sizes) {
          await frame(p,w,h);
          await layout(p,"live "+step);
          if (!step && [320,1366].includes(w)) await capture(p,"open-"+index+"-"+arm+"-"+w);
          if (step===2 && [320,1366].includes(w) && index===0 && arm===0) await capture(p,"draft-"+w);
        }
      }
      if(step===2) {
        await click(p,"#help");
        await teach(p);
      }
      await frame(p,arm ? 390 : 1366,arm ? 790 : 710);
      await move(p,step===2 ? arm : (step+arm)%3, arm ? "touch" : "mouse");
    }
    const done = await state(p);
    assert.ok(["won","lost"].includes(done.phase));
    assert.equal(await p.getAttribute('[data-slot="'+arm+'"]',"data-done"),"true");
    await click(p,"#help");
    await teach(p);
    assert.deepEqual(await state(p),done);
    for (const [w,h] of sizes) {
      await frame(p,w,h);
      await layout(p,"terminal");
    }
    if(!arm) {
      assert.equal(await p.textContent("#continue"),"Play Test B");
      if (index) {
        await click(p,"#continue");
      } else {
        // Replaying, then refreshing, must preserve completion on the first side.
        await click(p,"#repeat");
        await move(p,1);
        await click(p,"#restart");
        await p.reload();
        assert.equal((await state(p)).path,"");
        assert.equal(await p.getAttribute('[data-slot="0"]',"data-done"),"true");
        await unfinished(p);
        assert.equal(await p.textContent("#finish-test"),"Play Test B →");
        if (n===0) {
          for (const [w,h] of sizes) {
            await frame(p,w,h);
            await layout(p,"unfinished");
            if ([320,1366].includes(w)) await capture(p,"gate-"+w);
          }
        }
        await click(p,"#finish-test");
      }
      assert.equal(await p.getAttribute('[data-slot="1"]',"aria-pressed"),"true");
    } else {
      assert.equal(await p.textContent("#continue"),"Vote & reveal");
      assert.equal(await p.textContent("#vote"),"Vote & reveal");
    }
  }
}

async function compareButtons(p, index, result, seed=733) {
  // Reconstruct button positions and expected outcomes without calling the viewer.
  const cases = await p.evaluate(({index, result, seed}) => {
    const pair = JSON.parse(document.getElementById("data").textContent).studies[index];
    const sides = ["A","B"].map(k =>
      pair.sides.find(s=>s.meta.sha256===result.builds[k].sha256).final.chart);
    const paths = [["Example",pair.comparison.path,733]];
    paths.push(["Your Test A buttons","010012",seed]);
    paths.push(["Your Test B buttons","121120",seed]);
    const distinct = weather => {
      const ends = sides.map(c => c.skies[weather]);
      const finished = Object.keys(ends[0]).filter(k=>k.length===6).sort();
      const wins = ends.map(g=>finished.filter(k=>g[k].km>=22));
      return wins.map((w,i)=>w.filter(k=>!wins[1-i].includes(k)));
    };
    const only = distinct(seed);
    for(const [i,title] of ["Only Test A delivers","Only Test B delivers"].entries()) {
      if(only[i].length) paths.push([title,only[i][0],seed]);
    }
    return paths.map(([key,path,weather]) => {
      const ends=sides.map(c=>c.skies[weather]);
      let first;
      for(let n=1;n<=6;n++) {
        const [a,b] = ends.map(nodes=>nodes[path.slice(0,n)]);
        if(a.km!==b.km || a.fuel!==b.fuel) { first=n;break; }
      }
      return {key, path, first, weather, only:distinct(weather).map(x=>x.length), states:sides.map(c=>{
        const s=c.skies[weather][path];
        const choices=[...path].map((d,n)=>c.cards[c.skies[weather][path.slice(0,n)].cards[d]].name);
        return {km:s.km,fuel:s.fuel,names:choices.join(" → ")};
      })};
    });
  },{index,result,seed});
  const selectors = all(p,".route-picker");
  assert.equal(await selectors.count(),2);
  assert.equal(await selectors.first().locator("option").count(),cases.length);
  const selected = result.choice==="Test A" ? "Your Test A buttons" : "Your Test B buttons";
  assert.deepEqual(await selectors.evaluateAll(s=>s.map(t=>t.value)),[selected,selected]);
  for(const [i,row] of cases.entries()) {
    await selectors.nth(i%2).selectOption({value:row.key});
    for(const [j,r] of row.states.entries()) {
      assert.equal(await selectors.nth(j).inputValue(),row.key);
      assert.equal(await selectors.nth(j).locator("option:checked").textContent(),row.key+" · Weather "+row.weather);
      const card = all(p,".same-route").nth(j);
      assert.equal(await card.locator(".button-path").textContent(),
        [...row.path].map(i=>+i+1).join(" → "));
      const text = await card.textContent();
      assert.ok(text.includes(r.names) && text.includes(r.km+" km · "+r.fuel+" fuel"));
      assert.ok(text.includes(row.first ? "Step "+row.first+" · " : "Matching counters"));
      assert.ok(text.includes("A wins "+row.only[0]+" that B misses. B wins "+row.only[1]+" that A misses."));
    }
  }
  await selectors.first().selectOption("Example");
}

async function checkNotes(p, index, linked, expected, online) {
  const notes = await p.evaluate(i => {
    const pair = JSON.parse(document.getElementById("data").textContent).studies[i];
    const side = pair.sides.find(s => s.meta.funatlas);
    return side.calls.map(row => side.postRun?.[row.reply_sha256]?.note).filter(Boolean);
  }, index);
  assert.deepEqual(await linked.locator(".post-run .copy").allTextContents(), notes);
  assert.equal(await all(p, ".post-run").count(), notes.length);
  assert.ok(notes.length, "Expected post-run annotations for this comparison");
  const links = linked.locator(".note-links button");
  const summary = linked.locator(".review-index summary");
  await summary.click();
  assert.equal(await links.count(), notes.length);
  for (let i=0; i<notes.length; i++) {
    await links.nth(i).click();
    assert.equal(await p.evaluate(() => document.activeElement.querySelector(".copy")?.textContent),notes[i]);
  }
  if (!online) {
    await frame(p,320,585);
    await all(p,".small-toggle button").nth(expected).click();
    await links.last().click();
    await capture(p,"post-run-"+index+"-320");
    await frame(p,1366,710);
  }
  await summary.click();
  await linked.locator(".reading").evaluate(n => {n.scrollTop=0;});
}

async function reveal(p,mode,index) {
  const online = mode==="online";
  const choice = online ? ["B","tie"][index] : ["A","neither"][index];
  await click(p,"#continue");
  assert.equal(await all(p,"#submit-vote").isDisabled(),true);
  await click(p,'input[value="'+choice+'"]');
  const notes = 'Disposable browser check. <img src=x onerror="throw Error()"> '+choice;
  await all(p,"#notes").fill(notes);
  await click(p,"#submit-vote");
  assert.equal(await all(p,".review .column-title").count(),2);
  if (online) {
    if(!index) await p.waitForFunction(() => document.querySelector("#delivery-status").textContent.includes("Retrying"));
    await p.waitForFunction(() => /Receipt [a-f0-9]{16}/.test(document.querySelector("#delivery-status").textContent));
  }
  const wait = p.waitForEvent("download");
  await click(p,".review-tools button:first-of-type");
  const download = await wait;
  const result = JSON.parse(await fs.readFile(await download.path(),"utf8"));
  await download.delete();
  assert.equal(result.notes,notes);
  assert.deepEqual(Object.keys(result).sort(), ["builds","choice","experiment","initialSeed","notes","pair"]);
  assert.equal(result.choice,{A:"Test A",B:"Test B",tie:"Both equally",neither:"Neither"}[choice]);
  assert.notEqual(result.builds.A.funatlas,result.builds.B.funatlas);
  proof[mode].push(result);
  const columns = await all(p,".column-title h3").allTextContents();
  for(const [i,key] of ["A","B"].entries())
    assert.equal(columns[i],"Test "+key+" · "+(result.builds[key].funatlas ? "With FunAtlas" : "Independent"));
  const evidence = await p.evaluate(index => {
    const pair = JSON.parse(document.getElementById("data").textContent).studies[index];
    const side = pair.sides.find(s=>s.meta.funatlas);
    const cited = side.calls.filter(r=>r.success && r.tool==="consult_design" &&
      r.reply.structuredContent.sources?.length).at(-1);
    const dates = side.calls.filter(r=>r.success && r.tool==="inspect_change_context")
      .flatMap(r=>r.reply.structuredContent.links)
      .flatMap(x=>x.review_timing==="earlier" ? [x.review.key,x.change.key] : [x.change.key,x.review.key]);
    return {question:cited?.arguments.question, dates};
  },index);
  const linked = all(p,".columns article").nth(result.builds.A.funatlas ? 0 : 1);
  assert.equal(await all(p,".advice .question").count(),evidence.question ? 1 : 0);
  if (evidence.question) {
    assert.equal(await linked.locator(".advice .question").textContent(),evidence.question);
    assert.ok(await linked.locator(".advice .citation").count());
  }
  const replays = all(p,".draft-replay");
  assert.equal(await replays.count(), 2);
  const personal = await replays.locator("summary").allTextContents();
  assert.deepEqual(personal.map(t=>t.startsWith("Your last flight plan")), [true,true]);
  await frame(p,1366,710);
  const tops = await all(p,".reading").evaluateAll(items => items.map(item => item.getBoundingClientRect().top));
  assert.equal(tops[0], tops[1], "The two replay panels should start at the same height");
  if (!online && await linked.locator(".maker-note table").count()) {
    await linked.locator(".maker-note table").first().evaluate(n => n.scrollIntoView({block:"center"}));
    await capture(p,"maker-note-"+index);
    await linked.locator(".reading").evaluate(n => {n.scrollTop=0;});
  }
  await compareButtons(p,index,result);
  await replays.nth(1).locator("summary").click();
  const replay = await replays.nth(1).innerText();
  assert.ok(replay.includes("of 243 plans") && replay.includes("Weather 733"));
  assert.equal(await replays.first().getAttribute("open"),null);
  for (let chapter=0;chapter<4;chapter++) {
    await all(p,".chapters button").nth(chapter).click();
    for (const [w,h] of [[1366,710],[844,340],[390,790],[320,585]]) {
      await frame(p,w,h);
      await layout(p,"review "+chapter);
      if (w<755) {
        await all(p,".small-toggle button").nth(1).click();
        assert.equal(await all(p,".columns article").nth(1).isVisible(),true);
        await all(p,".small-toggle button").first().click();
      }
      if (!index && !online && w===1366) await capture(p,"review-"+chapter);
    }
    await frame(p,1366,710);
    if (chapter===1) {
      assert.deepEqual(await linked.locator(".change-pair code").allTextContents(),evidence.dates);
      const expected = result.builds.A.funatlas ? 0:1;
      assert.equal(await all(p,".columns article").nth(1-expected).locator(".call").count(),0);
      assert.ok(await all(p,".columns article").nth(expected).locator(".call .question").count());
      await checkNotes(p,index,linked,expected,online);
      const independent = await p.evaluate(() => {
        const [a,b] = document.querySelectorAll(".reading");
        a.scrollTop=150;
        return a.scrollTop>0 && b.scrollTop===0;
      });
      assert.ok(independent,"journal columns must scroll independently");
    }
    if (chapter===2) {
      assert.equal(await all(p,".trail-review").count(),3);
      for(const panel of await all(p,".trail-review").all()) {
        await panel.locator(".step-list button").last().click();
        assert.ok((await panel.locator("h4").textContent()).startsWith("Step 6"));
      }
    }
    if(chapter===3) {
      const sections = await all(p,".reading > section:first-child").all();
      await sections[1].locator("summary").first().click();
      assert.equal(await sections[0].locator("details[open]").count(),0);
      assert.equal(await sections[0].textContent(),await sections[1].textContent());
    }
  }
  await close(p);
  return result;
}

async function sweep(p,side,seed) {
  // Reapply the public API for every terminal sequence. Inspect each distinct DOM state
  // once. No solution data is provided to the real automated player or a maker.
  await frame(p,320,585);
  const states = await p.evaluate(({side,seed}) => {
    const {chart,proof} = side.final, nodes = chart.skies[seed], seen = new Set();
    const states = new Map(), faces = new Set();
    const $ = id => document.getElementById(id);
    const expect = (ok, message) => { if(!ok) throw Error(message); };
    const qa = window.gameQA;
    let wins=0, total=0;
    function check(path) {
      if(seen.has(path)) return;
      seen.add(path);
      const row = nodes[path], live=qa.state();
      states.set(path,live);
      expect(live.path===path && live.seed===seed && row.km===live.km && row.fuel===live.fuel,"state mismatch");
      expect(+$("km").textContent===row.km && +$("fuel").textContent===row.fuel &&
        $("tank").querySelectorAll(".on").length===live.fuel &&
        $("flights").querySelectorAll(".on").length===live.left,"counter mismatch");
      expect(JSON.stringify(live)===JSON.stringify(qa.state()) && qa.act("pick4")===false &&
        JSON.stringify(live)===JSON.stringify(qa.state()),"unstable or invalid action");
      const cards=[...document.querySelectorAll(".card")];
      expect(cards.length===row.cards.length,"missing control");
      if(cards.length) expect($("tip").textContent===chart.tips[row.tip],"tip changed");
      for(const [i,card] of cards.entries()) {
        const last=chart.cards[row.cards[i]], after=nodes[path+i];
        const signature = row.cards[i]+"/"+live.phase;
        if(!faces.has(signature)) {
          faces.add(signature);
          const r=card.getBoundingClientRect();
          expect(r.x>=0 && r.right<=innerWidth && r.bottom<=innerHeight, "card outside phone");
          // The square sprite is deliberately cropped in its picture window.
          // Verify the window and require every line of text to fit.
          const picture=card.querySelector(".picture");
          const rect=picture.getBoundingClientRect();
          const image=getComputedStyle(picture,"::before");
          expect(image.backgroundImage!=="none" &&
            picture.style.getPropertyValue("--art-x")===(last.art%3*50)+"%" &&
            picture.style.getPropertyValue("--art-y")===(last.art>=3 ? "100%" : "0%"),
            "wrong card illustration");
          expect(rect.width>30 && rect.height>30 && rect.left>=r.left && rect.right<=r.right &&
            rect.top>=r.top && rect.bottom<=r.bottom,"art outside card");
          for(const n of [card,...card.querySelectorAll(".changes,.name,.note")])
            expect(n.scrollWidth<=n.clientWidth+1 && n.scrollHeight<=n.clientHeight+1,
              "clipped face on phone "+last.name+" / "+n.className);
        }
        expect(card.querySelector(".name").textContent===last.name && card.querySelector(".note").textContent===last.note,
          "card label drift");
        expect(card.dataset.action===live.actions[i] && card.getAttribute("aria-label")===live.hand[i].label &&
          !card.disabled,"incorrect active control");
        const labels=[...card.querySelectorAll(".changes strong")].map(el=>el.textContent);
        if(path.length===2) expect(labels.join("")==="Add to hand","paid free card");
        else {
          const fuel=after.fuel-row.fuel;
          expect(labels[0]==="+"+(after.km-row.km)+"km" &&
            labels[1]===(fuel>0 ? "+"+fuel : fuel<0 ? "−"+(-fuel) : "0")+"fuel","stale effect preview");
        }
      }
    }
    for (const path of Object.keys(nodes).filter(p=>p.length===6)) {
      expect(qa.reset(seed),"restart failed");
      check("");
      for(let i=0;i<6;i++){
        expect(qa.act("pick"+(+path[i]+1)),"legal play failed");
        check(path.slice(0,i+1));
      }
      const now=qa.state();
      expect(now.phase===(now.km>=22 ? "won":"lost") && !qa.act("pick1"),"ending mismatch");
      wins+=Number(now.phase==="won");
      total++;
    }
    expect(proof.routes[seed].won===wins && total===486 && seen.size===733,"outcome count drift");
    // Derive matches from the hands observed during play. Reordering a hand must
    // not change the name played. If no such action exists, no match is possible.
    const other = side.alternatives[seed];
    for (const path of [...seen].filter(p=>p.length===6)) {
      const opening = path.slice(0,2);
      const pick = Number(path[2]);
      const offers = states.get(opening).hand;
      let alternate = opening + (1-pick);
      for (let i=3; i<6; i++) {
        const name = states.get(path.slice(0,i)).hand[Number(path[i])].name;
        const target = name===offers[pick].name ? offers[1-pick].name : name;
        const index = states.get(alternate).hand.findIndex(c=>c.name===target);
        if(index<0) { alternate=undefined; break; }
        alternate += index;
      }
      expect(other[path]===alternate,"incorrect draft replay");
    }
    return [...seen].sort().map(path => states.get(path));
  },{side,seed});
  proof.states += states.length;
  proof.stateHashes[side.meta.sha256] ||= {};
  proof.stateHashes[side.meta.sha256][seed] =
    createHash("sha256").update(JSON.stringify(states)).digest("hex");
}

async function routes(p,index,result) {
  const pair = await p.evaluate(i => JSON.parse(document.getElementById("data").textContent).studies[i],index);
  assert.equal(result.pair,pair.id);
  for (const seed of [733,1991]) {
    if(seed===1991){await click(p,"#studies");await click(p,".picker .outline");}
    for (const [slot,key] of ["A","B"].entries()) {
      await tab(p,slot);
      const side=pair.sides.find(s=>s.meta.sha256===result.builds[key].sha256 &&
        s.meta.funatlas===result.builds[key].funatlas);
      assert.ok(side);
      await sweep(p,side,seed);
      for (const method of ["keyboard","mouse","touch"]) {
        await frame(p,method==="touch" ? 375 : 1366,method==="touch" ? 667 : 710);
        for (const outcome of ["win","loss"]) {
          const path=side.final.proof.routes[seed][outcome];
          await click(p,"#restart");
          for(const button of path) await move(p,button,method);
          const end = await state(p);
          assert.equal(end.phase,outcome==="win"?"won":"lost");
          await click(p,"#repeat");
          assert.equal((await state(p)).path,"");
          proof.routes.push({pair:pair.id,build:side.meta.sha256,connected:side.meta.funatlas,
            seed,method,outcome,path});
        }
      }
    }
    if(seed===1991) {
      await frame(p,1366,710);
      for(const [i,path] of ["010012","121120"].entries()) {
        await tab(p,i);
        for(const button of path) await move(p,button);
      }
      await click(p,"#vote");
      await compareButtons(p,index,result,seed);
      await close(p);
    }
  }
}

async function run(browser,mode) {
  console.log(engine,mode);
  const local=mode==="offline";
  const p=await page(browser,local);
  for(let i=0; i<2; i++) {
    if (i) {
      await click(p,"#studies");
      assert.equal(await all(p,".studio-link").count(),local?0:1);
      await study(p,i);
      assert.equal(await p.textContent("#studies"),"Shared draft");
    }
    await preview(p,local?0:1,i);
    const result=await reveal(p,mode,i);
    if(local) await routes(p,i,result);
    if(!local) {
      await p.reload();
      await click(p,"#vote");
      assert.ok((await p.textContent("#delivery-status")).includes("Receipt"));
      await close(p);
    }
  }
  await p.close();
}

(async()=>{
  const browser=await require("playwright")[engine].launch();
  try {
    proof.version=browser.version();
    await run(browser,"offline");
    await run(browser,"online");
    assert.equal(proof.states,733*8);
    assert.deepEqual(proof.errors,[]);
    await fs.writeFile(trace,JSON.stringify(proof));
  } finally {await browser.close();}
})().catch(error => { console.error(error, proof.errors); process.exitCode=1; });
