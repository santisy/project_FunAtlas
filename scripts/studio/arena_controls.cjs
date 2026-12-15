/* Check modal focus, settings, real restart, replay and backtracking with motion enabled. */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const {chromium} = require("playwright");
const paths = JSON.parse(fs.readFileSync("/game/paths.json"));
const problems = [];
const scenarios = [];

async function check(browser, width, height) {
  const touch = width < 600, gesture = touch ? "tap" : "click";
  const page = await browser.newPage({viewport:{width,height}, isMobile:touch, hasTouch:touch,
    reducedMotion:"no-preference", offline:true, serviceWorkers:"block"});
  page.on("pageerror", e => problems.push(e.message.slice(0,200)));
  page.on("console", m => { if (m.type()==="error") problems.push(m.text().slice(0,200)); });
  page.setDefaultTimeout(4500);
  await page.goto("file:///game/index.html?seed=733");
  await page.waitForFunction(() => window.gameQA?.state().phase === "play");
  const state = () => page.evaluate(() => window.gameQA.state());
  const use = async locator => locator.first()[gesture]();
  const byName = name => page.getByRole("button", {name});
  const active = () => page.locator("dialog[open], [role=dialog]:visible");
  const initial = await state();
  const command = async id => {
    const escaped = await page.evaluate(s => CSS.escape(s), id);
    await use(page.locator(`button[data-action="${escaped}"]:visible:enabled`));
  };
  const start = async () => {
    await use(byName(/restart|start over/i));
    await active().first().waitFor();
  };
  try {
    const audio = page.locator('button[aria-label*="sound" i],button[title*="sound" i],button[aria-label*="mute" i],button[aria-label*="audio" i]').first();
    const readAudio = () => audio.evaluate(el => [el.title, el.ariaLabel, el.getAttribute("aria-pressed")]);
    const before = await readAudio();
    await use(audio);
    assert.notDeepEqual(await readAudio(), before);
    await use(audio);
    assert.deepEqual(await readAudio(), before);
    await use(byName(/how to play|help|rules/i));
    await active().first().waitFor();
    assert.ok((await active().first().innerText()).length > 100);
    await page.keyboard.press("Escape");
    await active().first().waitFor({state:"hidden"});
    assert.deepEqual(await state(), initial);
    await command(initial.actions.find(id=>id!=="end"));
    const middle = await state();
    await start();
    await page.keyboard.press("Escape");
    await active().first().waitFor({state:"hidden"});
    assert.deepEqual(await state(), middle);
    await start();
    await use(active().first().getByRole("button", {name:/restart|same|confirm|start over|yes/i}));
    await page.waitForFunction(() => window.gameQA.state().turn === 1);
    assert.deepEqual(await state(), initial);
    const reward = await page.evaluate(trace => {
      const api=window.gameQA;
      api.reset(trace.seed);
      for(const id of trace.actions) {
        if(api.state().phase==="reward") break;
        if(!api.act(id)) throw Error("Replay failed");
      }
      return api.state();
    }, paths.win);
    assert.equal(reward.phase, "reward");
    await page.waitForTimeout(800);
    await command(reward.actions[0]);
    const trade = await state();
    const back = trade.actions.find(id => /back|cancel|undo/i.test(id));
    if (back) {
      await command(back);
      assert.deepEqual(await state(), reward);
    }
    await page.evaluate(trace => {
      const api=window.gameQA;
      api.reset(trace.seed);
      for(const id of trace.actions) if(!api.act(id)) throw Error("Replay failed");
    }, paths.loss);
    assert.equal((await state()).phase, "lost");
    await page.waitForTimeout(800);
    // Match the ending CTA, since a restart button may still exist behind it.
    await use(byName(/^(play again|try again|replay|new (game|journey|run))\b/i));
    await page.waitForFunction(() => window.gameQA.state().phase === "play");
    const fresh = await state();
    assert.equal(fresh.stage, 1);
    assert.equal(fresh.turn, 1);
    scenarios.push({width,height,gesture,soundToggle:true,help:true,escape:true,cancelRestart:true,
      restart:true,rewardBack:!!back,replay:true,seedChanged:fresh.seed!==initial.seed});
  } catch(err) {
    await page.screenshot({path:"/output/controls-failure.png"});
    console.error(await page.locator("button:visible").evaluateAll(bs=>bs.map(b =>
      [b.id,b.ariaLabel,b.title,b.innerText.substring(0,50)])));
    throw err;
  } finally {await page.close();}
}
(async()=>{
  const browser = await chromium.launch({args:["--disable-gpu","--disable-webgl","--disable-background-networking"]});
  try {
    for (const [w,h] of [[1366,710],[390,790],[320,585]]) await check(browser,w,h);
    assert.deepEqual(problems,[]);
    fs.writeFileSync("/output/controls.json",JSON.stringify({chromium:browser.version(),problems,scenarios},null,2)+"\n");
    console.log(scenarios.length, "control checks passed");
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
