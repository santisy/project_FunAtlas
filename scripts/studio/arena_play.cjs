/* Verify switching, isolation, voting and local export with real browser input. */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const {chromium} = require("playwright");
const url = process.argv[2] || "file:///game/index.html";
const out = process.argv[3] || "/output";
const problems = [];
const summary = {contexts: [], problems};

async function test(browser, width, height, choice) {
  const phone = width < 600, input = phone ? "tap" : "click";
  const ctx = await browser.newContext({
    viewport:{width,height}, isMobile:phone, hasTouch:phone, serviceWorkers:"block",
    offline:url.startsWith("file:"), acceptDownloads:true, deviceScaleFactor:1,
  });
  const page = await ctx.newPage();
  page.setDefaultTimeout(10000);
  page.on("pageerror", e => problems.push(e.message.substring(0, 180)));
  page.on("console", m => {
    if (m.type() === "error") problems.push(m.text().substring(0, 180));
  });
  page.on("request", r => {
    if (r.url() !== url && !/^(data:|blob:|about:)/.test(r.url()))
      problems.push("Unexpected URL " + r.url().slice(0,80));
  });
  await page.goto(url, {timeout:30000});
  const control = id => page.locator("#" + id);
  const use = id => control(id)[input]();
  const frame = async letter => {
    const element = await page.locator("#panel-" + letter + " iframe").elementHandle();
    const target = await element.contentFrame();
    try { await target.waitForFunction(() => window.gameQA?.state()?.phase === "play"); }
    catch (err) {
      console.error("Frame failed", letter, problems.slice(0,4));
      throw err;
    }
    return target;
  };
  const state = f => f.evaluate(() => window.gameQA.state());
  const screenshot = async label => {
    await page.waitForTimeout(650);
    await page.screenshot({path:`${out}/${width}-${label}.png`});
  };
  async function play(f, start) {
    const legal = start.actions.filter(id => id !== "end");
    const escaped = await f.evaluate(id => CSS.escape(id), legal[0]);
    const card = f.locator(`button[data-action="${escaped}"]:enabled:visible`).first();
    await card[input]();
    await f.waitForFunction(old => JSON.stringify(window.gameQA.state()) !== old, JSON.stringify(start));
    return state(f);
  }
  const a = await frame("A"), b = await frame("B");
  const firstA = await state(a), firstB = await state(b);
  for (const f of [a,b]) {
    const isolated = await f.evaluate(() => {
      let parentBlocked = false, storageBlocked = false;
      try { void window.parent.document; } catch { parentBlocked = true; }
      try { void window.localStorage; } catch { storageBlocked = true; }
      return parentBlocked && storageBlocked;
    });
    assert.ok(isolated, "Frames need opaque origins");
  }
  await screenshot("A");
  const geometry = await page.evaluate(() => {
    const parts = [...document.querySelectorAll("header button")].map(b => b.getBoundingClientRect());
    return {width: innerWidth, height: innerHeight, overflow: document.documentElement.scrollWidth - innerWidth,
      unclipped: parts.every(r => r.left >= 0 && r.right <= innerWidth + 0.1 && r.height > 30),
      separate: parts.every((r,i) => !i || parts[i-1].right <= r.left + 0.1)};
  });
  assert.ok(geometry.overflow === 0 && geometry.unclipped && geometry.separate, JSON.stringify(geometry));
  assert.equal(await control("tab-A").getAttribute("aria-selected"), "true");
  assert.equal(await control("mapping").textContent(), "");
  const nextA = await play(a, firstA);
  assert.deepEqual(await state(b), firstB);
  await use("open");
  assert.ok(await control("first").isVisible());
  assert.ok(!await control("ballot").isVisible());
  await use("try-other");
  assert.equal(await control("tab-B").getAttribute("aria-selected"), "true");
  await screenshot("B");
  const nextB = await play(b, firstB);
  await use("tab-A");
  assert.deepEqual(await state(a), nextA);
  await use("tab-B");
  assert.deepEqual(await state(b), nextB);
  await control("tab-B").press("ArrowLeft");
  assert.equal(await control("tab-A").getAttribute("aria-selected"), "true");
  await use("open");
  assert.ok(await control("ballot").isVisible());
  const submit = page.locator('button[type="submit"]');
  assert.ok(await submit.isDisabled());
  await screenshot("vote");
  await page.locator(`input[value="${choice}"]`).check();
  assert.ok(await submit.isEnabled());
  await control("notes").fill("A local QA choice only.");
  await submit[input]();
  const mapping = await control("mapping").textContent();
  const review = await page.locator("#mapping .pane").count() === 2;
  if (review) {
    assert.ok(mapping.includes("With FunAtlas") && mapping.includes("Without FunAtlas"));
  } else {
    assert.ok(mapping.includes("Codex with FunAtlas") && mapping.includes("Codex alone"));
  }
  assert.ok(!await control("ballot").isVisible());
  const download = page.waitForEvent("download");
  await use("download");
  const data = JSON.parse(fs.readFileSync(await (await download).path(), "utf8"));
  assert.equal(data.notes, "A local QA choice only.");
  assert.equal(data.choice, {A:"Test A", B:"Test B", tie:"Both equally", neither:"Neither"}[choice]);
  const {A,B} = data.builds;
  assert.notEqual(A.funatlas, B.funatlas);
  assert.equal(A.funatlas, A.successfulCalls > 0);
  assert.equal(B.funatlas, B.successfulCalls > 0);
  assert.notEqual(A.sha256, B.sha256);
  if (review) {
    for (const [letter,game] of Object.entries(data.builds)) {
      const pane = page.locator(".pane-" + letter);
      assert.equal(await pane.locator(".access").textContent(), game.funatlas ? "With FunAtlas" : "Without FunAtlas");
      assert.equal(await pane.locator(".exchange .ok").count(), game.successfulCalls);
    }
  } else {
    assert.ok(mapping.includes("Test " + (A.funatlas ? "A" : "B") + "Codex with FunAtlas"));
  }
  await use("close");
  assert.deepEqual(await state(a), nextA);
  assert.deepEqual(await state(b), nextB);
  await page.reload({timeout:30000});
  await frame("A");
  await use("open");
  assert.equal(await control("mapping").textContent(), mapping);
  assert.ok(await control("result").isVisible());
  summary.contexts.push({geometry, input, vote:choice, isolated:true, preservedOnSwitch:true,
    exportChecked:true, restoredReveal:true, build:data.pair});
  await ctx.close();
}

(async () => {
  const browser = await chromium.launch({args:["--disable-gpu", "--disable-webgl", "--disable-background-networking"]});
  try {
    summary.chromium = browser.version();
    for (const args of [[1366,768,"A"],[390,844,"B"],[320,640,"tie"],[1024,768,"neither"]])
      await test(browser, ...args);
    assert.deepEqual(problems, []);
    summary.passed = true;
    console.log(JSON.stringify(summary));
  } finally {
    fs.writeFileSync(out + "/switch.json", JSON.stringify(summary, null, 2) + "\n");
    await browser.close();
  }
})().catch(err => {console.error(err); process.exitCode = 1;});
