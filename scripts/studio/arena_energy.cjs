/* Play the packaged Wispwood build. Identify the game without assuming an A/B assignment. */
"use strict";
const assert = require("node:assert/strict");
const {pathToFileURL} = require("node:url");
const {chromium} = require("playwright");
const target = process.argv[2];
const url = target === "http://127.0.0.1:8866/" ? target : pathToFileURL(target).href;

async function exercise(browser, mobile) {
  const page = await browser.newPage({
    viewport: mobile ? {width:390,height:844} : {width:1366,height:768},
    isMobile:mobile, hasTouch:mobile, serviceWorkers:"block",
    reducedMotion:mobile ? "reduce" : "no-preference", offline:url.startsWith("file:"),
  });
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("request", req => {
    if (req.url() !== url && !/^(about|data|blob):/.test(req.url())) errors.push(req.url().slice(0,90));
  });
  page.setDefaultTimeout(12000);
  await page.goto(url, {timeout:30000});
  const use = locator => mobile ? locator.tap() : locator.click();
  let game;
  for (const label of ["A","B"]) {
    const iframe = await page.locator("#panel-" + label + " iframe").elementHandle();
    const candidate = await iframe.contentFrame();
    if (await candidate.evaluate(() => Array.isArray(window.gameQA?.state().wisps))) {
      game = candidate;
      await use(page.locator("#tab-" + label));
      break;
    }
  }
  assert.ok(game);
  const card = id => game.locator(`[data-action="${id}"]`);
  const check = async (energy, caught, cost = null) => {
    const got = await game.evaluate(() => {
      const state = window.gameQA.state();
      const el = id => document.getElementById(id);
      const shown = el("energyChange").getClientRects().length > 0;
      const rect = el("energyChange").getBoundingClientRect();
      return {number: el("energy").textContent, actual: state.energy, caught: state.wispsCaught,
        cost: shown ? el("energyCost").textContent : null,
        refund: shown ? el("energyRefund").textContent : null,
        inBounds: rect.left >= 0 && rect.right <= innerWidth && rect.bottom <= innerHeight};
    });
    assert.deepEqual(got, {number:String(energy),actual:energy,caught,cost:cost ? "−"+cost : null,
      refund:cost ? "+1" : null,inBounds:true});
  };
  await check(3,0);
  await use(card("c3"));
  await check(2,0);
  if (!mobile) {
    await card("c5").hover();
    assert.match(await game.locator("#hint").textContent(), /2 − 1 \+ 1 = 2/);
  }
  await use(card("c5"));
  await check(2,1,1);
  assert.match(await game.locator("#announce").textContent(), /Card cost 1 energy. Wisp restored 1/);
  assert.equal(await game.evaluate(() => window.gameQA.act("c5")), false);
  await page.waitForTimeout(1050);
  await check(2,1,1);
  await use(card("c4"));
  await check(0,1);
  await use(card("end"));
  await check(3,1);
  // Overshooting a wisp never refunds. A second seed puts it exactly seven steps away.
  await game.evaluate(() => window.gameQA.reset(733));
  await use(card("c4"));
  await check(1,0);
  await game.evaluate(() => window.gameQA.reset(1));
  await use(card("c4"));
  await check(2,1,2);
  await use(card("end"));
  await check(3,1);
  await game.evaluate(() => {
    const api = window.gameQA;
    api.reset(733); api.act("c3"); api.act("c5"); api.reset(733);
  });
  await check(3,0);
  assert.deepEqual(errors, []);
  await page.close();
}

(async () => {
  const browser = await chromium.launch({args:["--disable-gpu","--disable-webgl","--disable-background-networking"]});
  try {
    await exercise(browser, false);
    await exercise(browser, true);
    console.log("Energy receipts passed for desktop and touch with reduced motion.");
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
