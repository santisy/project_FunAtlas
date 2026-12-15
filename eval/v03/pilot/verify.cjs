// Independent test for both retained pilots. Run from the corresponding game directory.
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const html = fs.readFileSync("index.html", "utf8");
const source = html.match(/<script id="rules">([\s\S]+?)<\/script>/)[1];
const create = vm.runInNewContext(source + "\ncreateGame", Object.create(null), {timeout:1000});
const paths = JSON.parse(fs.readFileSync("paths.json","utf8"));

const json = game => JSON.stringify(game.state());
function play(seed, actions) {
  const game = create(seed);
  const start = json(game);
  const states = [start];
  for (const id of actions) {
    const before = game.state();
    assert.ok(before.actions.includes(id), id);
    assert.equal(game.act("__invalid"), false);
    assert.equal(json(game), states.at(-1));
    assert.equal(game.act(id), true);
    states.push(json(game));
  }
  const end = game.state();
  assert.equal(end.actions.length, 0);
  assert.equal(game.act("end"), false);
  assert.equal(json(game), states.at(-1));
  game.reset(seed);
  assert.equal(json(game), start);
  return states;
}

for (const [key,phase] of [["win","won"],["loss","lost"]]) {
  const {seed,actions} = paths[key];
  const states = play(seed, actions);
  assert.deepEqual(play(seed, actions),states);
  assert.equal(JSON.parse(states.at(-1)).phase, phase);
}

// Enumerate all legal first-turn sequences, including deliberately ending early.
let branches = 0;
function branch(prefix) {
  const game = create(733);
  for (const id of prefix) assert.ok(game.act(id));
  const before = game.state();
  assert.equal(before.turn, 1);
  assert.ok(before.energy >= 0 && before.light > 0 && before.light <= 20);
  assert.ok(before.actions.includes("end"));
  assert.ok(prefix.length <= 5);
  for (const id of before.actions) {
    if (id !== "end") branch([...prefix, id]);
    else branches++;
  }
}
branch([]);
assert.ok(branches > 10);

let transitions = 0;
for (let i = 0; i < 1024; i++) {
  const seed = [0,733,0xffffffff][i] ?? (Math.imul(i, 0x9e3779b9) >>> 0);
  const g = create(seed);
  let x = (seed ^ 0xc24e15) >>> 0;
  for (let j = 0; ; j++) {
    assert.ok(j < 300);
    const s = g.state();
    assert.ok(s.energy >= 0 && s.light >= 0 && s.light <= 20);
    assert.ok(s.stage >= 1 && s.stage <= 3 && s.turn >= 1);
    if (["lost","won"].includes(s.phase)) {
      assert.equal(s.actions.length, 0);
      break;
    }
    assert.ok(s.actions.length > 0);
    x = (Math.imul(1664525,x) + 1013904223) >>> 0;
    assert.equal(g.act(s.actions[x % s.actions.length]), true);
    transitions++;
  }
}
console.log(JSON.stringify({seeds:1024,transitions,branches,repeatable:true}));
