/* Exhaust the public puzzle. Do not read the maker's solutions or use hidden scoring. */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const {createHash} = require("node:crypto");
const {chromium} = require("playwright");

const hash = bytes => createHash("sha256").update(bytes).digest("hex");
const html = fs.readFileSync("/game/index.html", "utf8");
const rules = html.match(/<script\s+id=["']rules["']\s*>([\s\S]*?)<\/script>/)[1];
const create = vm.runInNewContext(rules + "\n;createKitchen", {}, {timeout: 1000});

function position(seed, path) {
  const game = create(seed);
  const limit = game.state().plays;
  assert(Number.isInteger(limit) && limit >= 4 && limit <= 6, "Invalid opening budget");
  for (const id of path) assert.equal(game.act(id), true, "Replay rejected " + id);
  const s = game.state();
  assert.notEqual(s, game.state(), "Reused mutable snapshot");
  assert.equal(s.stage, 1, "Extra level");
  assert.equal(s.turn, path.length + 1, "Turn drift");
  assert.equal(s.plays, limit - path.length, "Wrong remaining moves");
  assert(s.plays >= 0 && typeof s.summary === "string" && s.summary.trim().length);
  assert(Array.isArray(s.actions) && new Set(s.actions).size === s.actions.length);
  if (s.phase === "play") {
    assert(s.plays > 0 && s.actions.length >= 3 && s.actions.length <= 5, "Invalid hand");
    assert(s.actions.every(id => typeof id === "string" && /^[!-~]{1,64}$/.test(id)));
  } else {
    assert(["won","lost"].includes(s.phase) && s.actions.length === 0, "Invalid ending");
    assert(path.length >= 4 && path.length <= 6, "Wrong length");
    assert.equal(game.act(path.at(-1)), false, "Action enabled after the ending");
  }
  const before = JSON.stringify(s);
  assert.equal(game.act("__illegal_action__"), false);
  assert.equal(JSON.stringify(game.state()), before, "Invalid input mutated the game");
  return s;
}

function enumerate(seed) {
  const digest = createHash("sha256");
  const options = [], lengths = {};
  const prefix = JSON.parse(process.argv[2] ?? "null");
  const followups = prefix && Object.fromEntries(position(seed, prefix).actions.map(id =>
    [id, {won:0, lost:0}]));
  let nodes = 1;
  function visit(path, option) {
    const s = position(seed, path);
    nodes++;
    if (s.phase === "play") {
      for (const id of s.actions) visit([...path, id], option);
      return;
    }
    lengths[path.length] = (lengths[path.length] || 0) + 1;
    option[s.phase]++;
    if (prefix && prefix.every((id,i) => path[i] === id)) followups[path[prefix.length]][s.phase]++;
    if (s.phase === "won" && !option.solution) option.solution = {seed, path};
    digest.update(JSON.stringify([path, s.phase]) + "\n");
  }
  const first = position(seed, []);
  for (const id of first.actions) {
    const option = {id, won:0, lost:0};
    visit([id], option);
    assert(option.won, "No winning response after " + id);
    options.push(option);
  }
  const total = phase => options.reduce((sum, o) => sum + o[phase], 0);
  assert(total("lost"), "No possibility of failure");
  if (prefix) {
    assert(Object.keys(followups).length >= 3);
    const results = {sha256:hash(html), seed, prefix, followups};
    fs.writeFileSync("/output/continuations.json", JSON.stringify(results,null,2) + "\n");
  }
  return {seed, nodes, lengths, won:total("won"), lost:total("lost"),
    outcomes_sha256:digest.digest("hex"), options};
}

// For the seed sample a single constructive proof is sufficient.
function solve(seed, suggestion) {
  function search(path) {
    const s = position(seed, path);
    if (s.phase === "won") return path;
    if (s.phase === "lost") return null;
    const first = suggestion[path.length];
    const order = [...s.actions].sort((a,b) => Number(b === first) - Number(a === first));
    for (const id of order) {
      const result = search([...path, id]);
      if (result) return result;
    }
    return null;
  }
  const path = search([]);
  assert(path, "No solution on seed " + seed);
  return {seed, path};
}

async function replay(page, rows) {
  let actions = 0;
  for (let i = 0; i < rows.length; i += 8) {
    const group = rows.slice(i, i+8);
    const traces = await page.evaluate(group => group.map(({seed,path}) => {
      gameQA.reset(seed);
      const trace = [JSON.stringify(gameQA.state())];
      for (const id of path) {
        if (gameQA.act(id) !== true) throw Error("Browser rejected " + id);
        trace.push(JSON.stringify(gameQA.state()));
      }
      return trace;
    }), group);
    for (const [j, {seed, path}] of group.entries()) {
      const game = create(seed);
      const trace = [JSON.stringify(game.state())];
      for (const id of path) {
        assert(game.act(id));
        trace.push(JSON.stringify(game.state()));
      }
      assert.equal(game.state().phase, "won");
      assert.deepEqual(traces[j], trace, "Rules and browser disagree");
      actions += path.length;
    }
  }
  return {wins:rows.length, actions};
}

async function checkControls(page, path) {
  return page.evaluate(path => {
    gameQA.reset(733);
    let controls = 0, states = 0;
    for (const id of path) {
      const state = gameQA.state();
      const buttons = [...document.querySelectorAll("button[data-action]:enabled")];
      const ids = buttons.map(b => b.dataset.action);
      if (JSON.stringify(ids) !== JSON.stringify(state.actions)) throw Error("Card order mismatch");
      for (const b of buttons) {
        const r = b.getBoundingClientRect();
        const hit = document.elementFromPoint(r.x+r.width/2, r.y+r.height/2);
        if (!b.contains(hit) || r.width < 32 || r.height < 32 || r.x < -2 || r.y < -2 ||
            r.right > innerWidth+2 || r.bottom > innerHeight+2 || !b.getAttribute("aria-label")?.trim()) {
          throw Error("Unusable card " + b.dataset.action + " at " + innerWidth + "x" + innerHeight +
            " turn " + state.turn + " " + JSON.stringify(r));
        }
        controls++;
      }
      states++;
      if (!gameQA.act(id)) throw Error("Invalid control path");
    }
    if (gameQA.state().phase !== "won") throw Error("Failed to finish");
    return {states, controls};
  }, path);
}

async function main() {
  const tree = enumerate(733);
  const openings = tree.options.map(o => o.solution);
  const sample = Array.from({length:128}, (_,i) => [0,1,733,4294967295,2147483648][i] ??
    (Math.imul(i,2654435761) >>> 0));
  const witnesses = sample.map(seed => solve(seed, openings[0].path));
  const browser = await chromium.launch({args:["--disable-gpu", "--disable-webgl"]});
  const errors = [], scenarios = [];
  try {
    const page = await browser.newPage({offline:true, serviceWorkers:"block", reducedMotion:"reduce"});
    page.on("pageerror", e => errors.push(e.message));
    await page.goto("file:///game/index.html?seed=733");
    await page.waitForFunction(() => window.gameQA?.state()?.phase === "play");
    const replayed = {seeds:await replay(page,witnesses), openings:await replay(page,openings)};
    for (const [width,height] of [[1366,710],[390,790],[320,585],[844,340]]) {
      await page.setViewportSize({width,height});
      for (const {path} of openings) {
        const result = await checkControls(page, path);
        scenarios.push({width,height,opening:path[0],...result});
      }
    }
    assert.deepEqual(errors, []);
    const report = {sha256:hash(html), tree, replayed, witnesses, scenarios};
    fs.writeFileSync("/output/witnesses.json", JSON.stringify(report,null,2) + "\n");
    console.log("Seed 733", tree.won, "wins", tree.lost, "losses", tree.nodes, "prefixes");
  } finally { await browser.close(); }
}
main().catch(e => { console.error(e); process.exitCode = 1; });
