/* Enumerate real first-turn actions. A local tradeoff is not an estimate of enjoyment. */
"use strict";
const {chromium} = require("playwright");
const fs = require("node:fs");
const assert = require("node:assert/strict");
const crypto = require("node:crypto");

function enumerate(seed) {
  const api = window.gameQA;
  const queue = [[]], lines = [];
  while (queue.length) {
    if (queue.length + lines.length > 5000) throw Error("Enumeration exceeds the experiment bound");
    const path = queue.shift();
    api.reset(seed);
    for (const id of path) if (api.act(id)!==true) throw Error("Non-repeatable prefix");
    const start = api.state();
    if (start.phase !== "play" || start.stage !== 1 || start.turn !== 1)
      throw Error("A first-turn crossing needs a separate outcome definition");
    if (!start.actions.includes("end")) throw Error("No voluntary end");
    const buttons = Array.from(document.querySelectorAll("button[data-action]:enabled"));
    for (const id of start.actions) {
      if (!buttons.some(el => el.dataset.action === id)) throw Error("Missing enabled action " + id);
      if (id !== "end") queue.push([...path,id]);
    }
    if (!api.act("end")) throw Error("Ending rejected");
    const s = api.state();
    if (s.phase !== "play" || s.stage !== 1 || s.turn !== 2) throw Error("Unexpected second hand");
    if (![s.steps,s.light].every(Number.isFinite)) throw Error("Unrecognized outcome");
    lines.push({steps:s.steps, light:s.light, actions:[...path,"end"]});
  }
  return lines;
}

function summarize(rows) {
  const pairs = new Map();
  for (const row of rows) {
    const key = row.steps + "," + row.light;
    if (!pairs.has(key)) pairs.set(key, {steps:row.steps,light:row.light,example:row.actions,count:0});
    pairs.get(key).count++;
  }
  const outcomes = [...pairs.values()].sort((a,b) => b.steps-a.steps || b.light-a.light);
  let best = -Infinity;
  const frontier = outcomes.filter(point => {
    if (point.light <= best) return false;
    best = point.light;
    return true;
  });
  const ids = new Set(rows.map(r=>r.actions[0]));
  const branches = [...ids].map(id=>{
    const options = rows.filter(r=>r.actions[0]===id);
    return {action:id, sequences:options.length, maxSteps:Math.max(...options.map(r=>r.steps)),
      maxLight:Math.max(...options.map(r=>r.light))};
  });
  return {
    sequences:rows.length, outcomePairs:outcomes.length, frontier, branches,
    enumeration_sha256:crypto.createHash("sha256").update(JSON.stringify(rows)).digest("hex"),
  };
}

(async()=>{
  const browser=await chromium.launch({args:["--disable-gpu","--disable-webgl","--disable-background-networking"]});
  const errors = [];
  try {
    const page = await browser.newPage({viewport:{width:1366,height:710},offline:true,reducedMotion:"reduce"});
    page.on("pageerror", e=>errors.push(e.message.slice(0,160)));
    await page.goto("file:///game/index.html?seed=733");
    const lines=await page.evaluate(enumerate,733);
    await page.reload();
    assert.deepEqual(await page.evaluate(enumerate,733),lines);
    assert.deepEqual(errors,[]);
    const result = {seed:733, horizon:"After the first End Turn", ...summarize(lines)};
    fs.writeFileSync("/output/openings.json", JSON.stringify(result,null,2)+"\n");
    console.log(result.sequences,result.outcomePairs,result.frontier.length);
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
