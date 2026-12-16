/* Probe only the loopback study site. No live consultation and no vote writes. */
"use strict";
const fs = require("node:fs/promises");
const path = require("node:path");
const assert = require("node:assert/strict");
const { chromium, webkit } = require("playwright");
const [base, out, engine="chromium", mode="production"] = process.argv.slice(2);
assert.match(base, /^http:\/\/127\.0\.0\.1:\d{2,5}$/);
assert.ok(["chromium","webkit"].includes(engine));
const profiles = [[1366,850],[390,844],[320,690]];

async function run(browser, width, height) {
  const context = await browser.newContext({ viewport:{width,height}, reducedMotion:"reduce" });
  const page = await context.newPage();
  page.setDefaultTimeout(9000);
  const issues = [];
  const met = new Set();
  page.on("pageerror", error => issues.push(error.message));
  page.on("response", r=> { if(!r.ok()) issues.push(new URL(r.url()).pathname+" "+r.status()); });
  await page.route("**/*", async route=>{
    const url=new URL(route.request().url());
    if(url.origin!==base||["/api/consult","/feedback"].includes(url.pathname)){
      issues.push("forbidden request "+url.pathname);
      return route.abort();
    }
    met.add(url.pathname);
    await route.continue();
  });
  const probe = async label=>{
    const box = await page.evaluate(()=>[document.documentElement.scrollWidth,innerWidth]);
    assert.ok(box[0]<=box[1]+1,label+" overflow "+box.join("/"));
    assert.equal(await page.locator("#alert").isVisible(),false,await page.locator("#alert").textContent());
  };
  const responseFor = (op,action)=>Promise.all([
    page.waitForResponse(r=>new URL(r.url()).pathname==="/api/"+op&&r.request().method()==="POST"),
    action()
  ]).then(async ([res])=>{assert.equal(res.status(),200,op);return res.json()});
  const data = async ()=>page.locator('[data-tab="data"]').click();
  const info = await responseFor("overview",()=>page.goto(base+"/studio"));
  await page.waitForFunction(()=>document.querySelector("#coverage")?.textContent.includes("player"));
  await probe("chat");
  await page.screenshot({path:path.join(out,engine+"-"+width+"-studio.jpg"),quality:80});
  await responseFor("titles",data);
  if (info.coverage.genres > 1) {
    assert.equal(Object.keys(info.by_genre).length,6);
    assert.equal(Object.values(info.by_genre).reduce((n,g)=>n+g.catalog,0),info.coverage.catalog);
    await page.locator("#breakdown summary").click();
    await probe("coverage");
    const totals = await page.locator("#cohorts tr").evaluateAll(rows => rows.map(row =>
      [...row.querySelectorAll("td")].map(n=>Number(n.textContent.replaceAll(",","")))
    ));
    const columns=["catalog","with_notes","with_players","with_ten_or_more_player_notes","both","reviews","discussions","changes","rules"];
    assert.deepEqual(totals,Object.keys(info.genres).map(k=>columns.map(c=>info.by_genre[k][c])));
    if (width<780) {
      for (const key of columns) {
        await page.locator("#cohortMetric").selectOption(key);
        const column=await page.locator("#cohorts td:visible").allTextContents();
        assert.deepEqual(column.map(v=>Number(v.replaceAll(",",""))),totals.map(row=>row[columns.indexOf(key)]));
        assert.ok(await page.locator(".cohort-table").evaluate(el=>el.scrollWidth<=el.clientWidth+1));
      }
      await page.locator("#cohortMetric").selectOption("with_players");
    }
    await page.locator("#breakdown").scrollIntoViewIfNeeded();
    await page.screenshot({path:path.join(out,engine+"-"+width+"-groups.jpg"),quality:80});
    for (const genre of Object.keys(info.genres)) {
      const section=await responseFor("titles",()=>page.locator("#genre").selectOption(genre));
      assert.equal(section.total,info.by_genre[genre].catalog);
      assert.ok(section.games.every(row=>row.genre===genre));
      for (const game of section.games) {
        assert.equal(Object.values(game.matched_sources).reduce((n,x)=>n+x,0),game.matched_keys.length);
      }
    }
    await page.locator("#breakdown summary").click();
    await responseFor("titles",()=>page.locator("#genre").selectOption(""));
    const players = await responseFor("titles",()=>page.locator("#channel").selectOption("players"));
    assert.equal(players.total,Object.values(info.by_genre).reduce((n,r)=>n+r.with_players,0));
    assert.ok(players.games.every(g=>g.matched_keys.length&&Object.keys(g.matched_sources)
      .every(k=>k==="discussion"||k==="review")));
    await page.locator("#detail .record-source").first().waitFor();
    assert.ok(await page.locator("#detail .note").evaluateAll(rows =>
      rows.length > 0 && rows.every(r=>["review","discussion"].includes(r.dataset.source))));
    await probe("player_titles");
    const detailed=await responseFor("titles",()=>page.locator("#depth").selectOption("condition_and_response"));
    assert.equal(detailed.total,Object.values(info.by_genre).reduce((n,r)=>n+r.games_with_condition_and_response,0));
    await page.locator("#detail .note").first().waitFor();
    assert.ok(await page.locator("#detail .note").evaluateAll(rows =>
      rows.length>0 && rows.every(r=>r.textContent.includes("Condition")&&r.textContent.includes("One reported response"))));
    await responseFor("titles",()=>page.locator("#channel").selectOption("announcement"));
    assert.equal(await page.inputValue("#depth"),"any");
    await responseFor("titles",()=>page.locator("#channel").selectOption(""));
  }
  await page.locator("#query").fill("Slay the Spire");
  const games=await responseFor("titles",()=>page.locator("#find button").click());
  assert.equal(games.games[0].app,646570);
  await page.locator("#detail .record-filters select").first().waitFor();
  await page.locator("#detail .record-filters select").first().selectOption("review");
  assert.ok(await page.locator("#detail .note").count()>0);
  assert.ok(await page.locator("#detail .note").count()<=8);
  assert.ok((await page.locator("#detail .record-source").allTextContents()).every(t=>t.includes("Steam review")));
  await probe("game");
  await page.locator("#passages").click();
  const roles=["review","announcement","store"];
  if(mode==="production"||info.coverage.discussion_notes)roles.push("discussion");
  if(info.coverage.wiki_rules)roles.push("wiki");
  for(const channel of roles) {
    await page.locator("#query").fill("");
    await page.locator("#channel").selectOption(channel);
    await page.locator("#query").fill("card");
    const evidence=await responseFor("search",()=>page.locator("#find button").click());
    assert.ok(evidence.length>0,"expected hits "+channel);
    assert.ok(evidence.every(r=>r.source===channel),channel);
    await page.locator("#detail .record-source").first().waitFor();
    if(channel==="wiki") {
      assert.ok(evidence.every(r=>r.kind==="rule"&&r.wiki.license==="CC-BY-SA-4.0"&&r.url===r.wiki.url));
      await page.locator("#detail .attribution").first().waitFor();
      const credit=await page.locator("#detail .attribution").first().innerText();
      assert.ok(credit.includes("Wikipedia contributors")&&credit.includes("CC BY-SA 4.0"));
      await probe("credit");
      await page.screenshot({path:path.join(out,engine+"-"+width+"-rules.jpg"),quality:80});
    }
    await probe(channel);
  }
  const result=await responseFor("perspectives",()=>page.locator("#views").click());
  assert.ok(result.comparisons.length&&result.total===info.coverage.paired_views);
  await page.locator("#detail .comparison").waitFor();
  assert.equal(await page.locator("#detail .note").count(),2);
  assert.ok(result.comparisons.every(r=>r.positive.app===r.negative.app && r.positive.experience.stance==="positive" && r.negative.experience.stance==="negative"));
  if(result.next_offset!==null) {
    const second=await responseFor("perspectives",()=>page.locator("#next").click());
    assert.notEqual(second.comparisons[0].positive.key,result.comparisons[0].positive.key);
    await responseFor("perspectives",()=>page.locator("#prev").click());
  }
  await page.locator("#detail .pairPin").waitFor();
  await probe("comparison");
  await page.screenshot({path:path.join(out,engine+"-"+width+"-views.jpg"),quality:80});
  await page.locator("#detail .pairPin").click();
  assert.equal(await page.locator("#pins button").count(),2);
  assert.equal(await page.locator("#origin").inputValue(),"players");
  await page.reload();
  await page.waitForFunction(()=>document.querySelectorAll("#pins button").length===2);
  if(info.coverage.genres>1){
    await page.locator("#referenceGenre").selectOption("arcade");
    await page.reload();
    await page.waitForFunction(()=>document.querySelector("#referenceGenre").value==="arcade");
  }
  await probe("restore");
  if(info.coverage.change_links){
    for(let i=0;i<2;i++)await page.locator("#pins button").first().click();
    await page.locator('[data-tab="data"]').click();
    const dated=await responseFor("timeline",()=>page.locator("#timeline").click());
    assert.equal(dated.total,info.coverage.change_links);
    assert.ok(dated.links.length);
    const example=dated.links[0];
    await page.locator("#detail .comparison time").first().waitFor();
    const ordered=await page.locator("#detail time").evaluateAll(elements=>elements.map(e=>e.dateTime));
    assert.deepEqual(ordered,[example.review.recorded,example.change.recorded].sort());
    assert.ok(ordered[0].slice(0,10)<ordered[1].slice(0,10));
    await probe("timeline");
    await page.screenshot({path:path.join(out,engine+"-"+width+"-timeline.jpg"),quality:80});
    if(dated.next_offset!==null){
      const more=await responseFor("timeline",()=>page.locator("#next").click());
      assert.ok(more.links.length);
      const first=await responseFor("timeline",()=>page.locator("#prev").click());
      assert.deepEqual(first.links[0],example);
    }
    const filtered=await responseFor("timeline",()=>page.locator("#timing").selectOption(example.review_timing));
    assert.ok(filtered.links.length&&filtered.links.every(r=>r.review_timing===example.review_timing));
    await page.locator("#detail .pairPin").click();
    assert.equal(await page.locator("#pins button").count(),2);
    assert.equal(await page.locator("#origin").inputValue(),"");
    assert.ok(["",example.review.genre].includes(await page.locator("#referenceGenre").inputValue()));
  }
  await page.locator('[data-tab="play"]').click();
  await probe("play");
  await page.screenshot({path:path.join(out,engine+"-"+width+"-play.jpg"),quality:80});
  assert.deepEqual(issues,[]);
  await context.close();
  return {width,height,channels:roles,comparisons:result.total,changeLinks:info.coverage.change_links||0,sameGame:true,pinsRestored:2,overflow:false,routes:[...met].sort(),edition:info.edition};
}

(async()=>{
  await fs.mkdir(out,{recursive:true});
  const browser=await ({chromium,webkit})[engine].launch();
  try {
    const pages=[];
    for (const [w,h] of profiles)pages.push(await run(browser,w,h));
    const report={engine,version:browser.version(),pages,failures:[]};
    await fs.writeFile(path.join(out,engine+"-studio.json"),JSON.stringify(report,null,2)+"\n");
    console.log(engine,"passed",profiles.length,"profiles");
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
