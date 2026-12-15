/* Off-network browser acceptance tests. The browser never gets access to either sibling. */
"use strict";
const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const fs = require("node:fs");
const { chromium } = require("playwright");

const paths = JSON.parse(fs.readFileSync("/game/paths.json", "utf8"));
const rounds = Number(process.argv[2] ?? 128);
const single = process.argv[3] === "single";
const errors = [];
const report = {viewports: [], routes: [], errors};
const terminal = {win: "won", loss: "lost"};
const hash = value => crypto.createHash("sha256").update(JSON.stringify(value)).digest("hex");
const viewport = (width, height) => ({width, height});

async function open(browser, size, touch, seed) {
  const page = await browser.newPage({
    viewport: size, hasTouch: touch, isMobile: touch, serviceWorkers: "block",
    offline: true, reducedMotion: "reduce", deviceScaleFactor: 1,
  });
  page.setDefaultTimeout(4000);
  page.on("pageerror", e => { if (errors.length < 6) errors.push(e.message.slice(0, 260)); });
  page.on("console", m => {
    if (m.type() === "error" && errors.length < 6) errors.push(m.text().slice(0, 260));
  });
  page.on("request", r => {
    if (!r.url().startsWith("file:///game/")) errors.push("Unexpected network request");
  });
  await page.goto("file:///game/index.html?seed=" + seed, {timeout: 10000});
  await page.waitForFunction(() => window.gameQA?.state()?.phase === "play");
  return page;
}

// Runs inside the page. No replacement for game logic or RNG.
function replay({seed, actions}) {
  const results = [];
  const api = window.gameQA;
  api.reset(seed);
  results.push(JSON.parse(JSON.stringify(api.state())));
  for (const id of actions) {
    if (!api.act(id)) throw Error(`Seed ${seed} rejected ${id} at ${results.length}`);
    results.push(JSON.parse(JSON.stringify(api.state())));
  }
  return results;
}

function walk({seeds, single}) {
  const api = window.gameQA;
  let transitions = 0, illegal = 0, longest = 0;
  const phases = new Set(), completed = [];
  for (const seed of seeds) {
    let x = (seed ^ 0xac5ead9) >>> 0;
    let last = 0;
    const trace = [];
    const check = (pass, text) => {
      if (!pass) throw Error(`Seed ${seed} at ${JSON.stringify(trace)}. ${text}`);
    };
    api.reset(seed);
    const start = JSON.stringify(api.state());
    const limit = api.state().plays;
    for (let i = 0; ; i++) {
      const state = api.state();
      const {phase, stage, turn, actions} = state;
      phases.add(phase);
      if (single) {
        check(Number.isInteger(limit) && limit >= 4 && limit <= 6 && i <= limit, "Play budget exceeded");
        check(stage === 1 && turn === i + 1 && state.plays === limit - i, "Wrong counters");
        check(["play","won","lost"].includes(phase), "Extra phase");
        if (phase === "play") check(i < limit && actions.length >= 3 && actions.length <= 5, "Choice count");
        else check(i >= 4, "Premature ending");
      }
      check(i < 320, "Possible loop");
      check(["play", "reward", "won", "lost"].includes(phase), "Unknown phase");
      check(Number.isInteger(stage) && stage >= 1 && stage <= 3 && stage >= last, "Invalid stage");
      check(Number.isInteger(turn) && turn > 0, "Invalid turn");
      check(Array.isArray(actions) && actions.every(id => typeof id === "string" && id.length > 0), "Bad actions");
      check(new Set(actions).size === actions.length, "Duplicate legal action");
      check(i > 0 || (stage === 1 && phase === "play" && actions.length >= 2), "Bad opening");
      last = stage;
      const before = JSON.stringify(state);
      check(api.act("__illegal_action__") === false && before === JSON.stringify(api.state()), "Illegal move changed state");
      illegal++;
      if (phase === "won" || phase === "lost") {
        check(actions.length === 0, "Terminal actions");
        check(single || phase !== "won" || stage === 3, "Early win");
        check(api.act(trace[trace.length - 1]) === false && before === JSON.stringify(api.state()), "Broke terminal state");
        longest = Math.max(longest, i);
        completed.push([seed, phase, i]);
        break;
      }
      check(actions.length > 0, "No available action");
      // Test randomness is independent of the game's own deck order.
      x = (Math.imul(x, 1664525) + 1013904223) >>> 0;
      const id = actions[Math.floor(actions.length * (x / 0x100000000))];
      trace.push(id);
      check(api.act(id) === true && before !== JSON.stringify(api.state()), "No-op legal action");
      transitions++;
    }
    api.reset(seed);
    check(start === JSON.stringify(api.state()), "Reset drift");
  }
  return {transitions, longest, illegal, phases: [...phases], completed};
}

async function checkViewport(page, size) {
  await page.waitForTimeout(500);
  const result = await page.evaluate(() => {
    const root = document.documentElement;
    const state = window.gameQA.state();
    const controls = state.actions.map(id => {
      const b = [...document.querySelectorAll("button[data-action]:enabled")].find(el =>
        el.dataset.action === id && el.offsetWidth && el.offsetHeight && getComputedStyle(el).visibility !== "hidden");
      if (!b) return {id, error: "No visible button"};
      const {x, y, width, height} = b.getBoundingClientRect();
      const inView = x >= -2 && x + width <= innerWidth + 2 && y >= -2 && y + height <= innerHeight + 2;
      const topmost = b.contains(document.elementFromPoint(x + width / 2, y + height / 2));
      return {id, inView, topmost, width: Math.round(width), height: Math.round(height)};
    });
    return {overflowX: root.scrollWidth - innerWidth, overflowY: root.scrollHeight - innerHeight, controls,
      brokenImages: Array.from(document.images).filter(i => !i.naturalWidth).length};
  });
  await page.screenshot({path:`/output/first-${size.width}x${size.height}.png`});
  report.viewports.push({...size, ...result});
  assert.ok(result.overflowX <= 2 && !result.brokenImages, JSON.stringify(result));
  assert.ok(result.controls.length >= 2 && result.controls.every(c => !c.error), JSON.stringify(result));
  assert.ok(result.controls.some(c => c.topmost), "First move unreachable");
}

async function route(browser, name, kind) {
  const trace = paths[name], touch = kind === "touch";
  const page = await open(browser, touch ? viewport(390, 790) : viewport(1366, 710), touch, trace.seed);
  const current = () => page.evaluate(() => window.gameQA.state());
  const initial = await current();
  const expected = await page.evaluate(replay, trace);
  assert.deepEqual(initial, expected[0], "URL seed mismatch");
  assert.deepEqual(expected, await page.evaluate(replay, trace), "Replay drift");
  assert.equal(expected.at(-1).phase, terminal[name]);
  assert.deepEqual(expected.at(-1).actions, []);
  if (single) {
    assert.ok(trace.actions.length >= 4 && trace.actions.length <= 6);
    for (const [i, state] of expected.entries()) {
      assert.equal(state.stage, 1);
      assert.equal(state.turn, i + 1);
      assert.equal(state.plays, initial.plays - i);
      if (i < trace.actions.length) assert.equal(state.phase, "play");
    }
  } else if (name === "win") {
    assert.deepEqual([...new Set(expected.filter(s => s.phase === "play").map(s => s.stage))], [1,2,3]);
    assert.ok(expected.filter(s => s.phase === "reward").length >= 2, "Missing deck decisions");
  }
  // A separate navigation discards all test state before actual input.
  await page.reload({waitUntil: "load"});
  await page.waitForFunction(() => window.gameQA?.state()?.phase === "play");
  assert.deepEqual(await current(), initial);
  let rewardShot = false;
  for (const [i, id] of trace.actions.entries()) {
    const state = await current();
    assert.deepEqual(state, expected[i], `${kind} step ${i}`);
    if (state.phase === "reward" && !rewardShot) {
      rewardShot = true;
      await page.waitForTimeout(470);
      await page.screenshot({path:`/output/${kind}-reward.png`});
    }
    const escape = await page.evaluate(value => CSS.escape(value), id);
    const button = page.locator(`button[data-action="${escape}"]:visible:enabled`).first();
    try {
      if (touch) await button.tap();
      else if (kind === "keyboard" && single) await page.keyboard.press(String(state.actions.indexOf(id) + 1));
      else if (kind === "keyboard") await button.press("Enter");
      else await button.click();
      await page.waitForFunction(next => JSON.stringify(window.gameQA.state()) === next, JSON.stringify(expected[i+1]));
    } catch (err) {
      await page.screenshot({path:`/output/failure-${kind}-${name}.png`});
      throw Error(`${name} ${kind}, step ${i}, id ${id}. ${err.message}`);
    }
  }
  assert.deepEqual(await current(), expected.at(-1));
  await page.waitForTimeout(480);
  await page.screenshot({path:`/output/${kind}-${name}.png`});
  report.routes.push({input:kind, outcome:name, seed:trace.seed, actions:trace.actions.length, trace_sha256:hash(expected)});
  await page.close();
}

async function checkWalks(browser) {
  const seeds = Array.from({length: rounds}, (_,i) => [0, 1, 733, 4294967295, 2147483648][i] ??
    (Math.imul(i, 2654435761) >>> 0));
  const res = {seeds: seeds.length, transitions: 0, invalidChecks: 0, longest: 0};
  const phases = new Set(), completed = [];
  const page = await open(browser, viewport(1200,740), false, 733);
  for (let i = 0; i < seeds.length; i += 8) {
    const r = await page.evaluate(walk, {seeds: seeds.slice(i, i + 8), single});
    res.transitions += r.transitions;
    res.invalidChecks += r.illegal;
    res.longest = Math.max(res.longest, r.longest);
    r.phases.forEach(p => phases.add(p));
    completed.push(...r.completed);
  }
  assert.equal(completed.length, rounds);
  report.walks = {...res, phases:[...phases], outcomes_sha256: hash(completed)};
  await page.close();
}

(async () => {
  const browser = await chromium.launch({args:["--disable-gpu", "--disable-webgl", "--disable-background-networking"]});
  report.chromium = browser.version();
  try {
    const screens = [[1366,710], [390,790], [320,585], [768,936], [1024,650], [1440,844]];
    if (single) screens.push([844,340], [1280,640], [375,610]);
    for (const [w,h] of screens) {
      const size = viewport(w,h);
      const page = await open(browser, size, w < 900, 733);
      await checkViewport(page, size);
      await page.close();
    }
    for (const kind of ["mouse","touch","keyboard"]) {
      for (const name of ["win","loss"]) await route(browser, name, kind);
    }
    await checkWalks(browser);
    assert.deepEqual(errors, []);
    console.log(JSON.stringify(report));
  } finally {
    fs.writeFileSync("/output/browser.json", JSON.stringify(report, null, 2));
    await browser.close();
  }
})().catch(e => { console.error(e); process.exitCode = 1; });
