'use strict';
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const source = fs.readFileSync(__dirname + '/index.html', 'utf8');
const paths = JSON.parse(fs.readFileSync(__dirname + '/paths.json', 'utf8'));
const scripts = Array.from(source.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g), match => match[1]);

// Minimal DOM for the actual click handlers and generated button markup.
// The separate Chromium previews cover layout and hit areas.
function mount(search = '') {
  const nodes = new Map();
  const listeners = {};
  function get(id) {
    if (!nodes.has(id)) {
      nodes.set(id, {
        id, hidden: id === 'shade', style: {}, dataset: {},
        innerHTML: '', querySelectorAll: () => [], focus() {}, setAttribute() {},
      });
    }
    return nodes.get(id);
  }
  const document = {
    getElementById: get,
    querySelector: get,
    addEventListener: (event, fn) => { listeners[event] = fn; },
  };
  const env = {window: {}, document, location: {search}, URLSearchParams};
  env.window = env;
  vm.runInNewContext(scripts.join('\n'), env);
  const qa = env.window.gameQA;
  function markup() {
    const html = get('counter').innerHTML;
    const buttons = [...html.matchAll(/<button [^>]*data-action="([^"]+)"[^>]*>/g)];
    for (const [tag] of buttons) {
      assert.match(tag, /aria-label="[^"]{15,}"/);
      assert.doesNotMatch(tag, / disabled/);
    }
    return buttons.map(m => m[1]);
  }
  function click(action, id = '') {
    listeners.click({target: {closest: () => ({dataset: {action}, id, setAttribute() {}})}});
  }
  return {qa, state: () => structuredClone(qa.state()), click, markup};
}
const {qa, state, markup, click} = mount();
const ui = mount('?seed=733');

function play(list, seed = 733) {
  qa.reset(seed);
  for (const action of list) assert.equal(qa.act(action), true, action);
  return state();
}
function checkButtons() {
  const s = state();
  assert.equal(new Set(s.actions).size, s.actions.length);
  assert.deepEqual(markup().sort(), s.actions.sort());
  assert(s.summary.length > 10);
  assert(!('stack' in s || 'rng' in s || 'undo' in s));
}
function replay(route, phase) {
  assert.equal(route.seed, 733);
  qa.reset(route.seed);
  ui.qa.reset(route.seed);
  let rewards = 0;
  const shifts = new Set();
  assert(route.actions.length >= 15 && route.actions.length <= 35);
  for (const id of route.actions) {
    const before = state();
    checkButtons();
    assert(before.actions.includes(id));
    assert.equal(qa.act('unknown'), false);
    assert.deepEqual(state(), before);
    assert.equal(qa.act(id), true);
    ui.click(id);
    const after = state();
    assert.deepEqual(after, ui.state());
    assert.equal(after.turn, before.turn + 1);
    assert(after.stage >= before.stage);
    if (before.phase === 'reward') {
      rewards++;
      const upgrade = before.offers.find(v => v.endsWith(id));
      assert.equal(after.deck.filter(v => v === upgrade).length, 2);
      assert.equal(after.stage, before.stage + 1);
      assert.equal(after.plays, 8 - after.stage);
      assert.equal(after.ladle, null);
      assert.deepEqual(after.needs, before.nextOrders);
    } else {
      shifts.add(before.stage);
      const p = before.previews[id];
      assert(p.count > 0, 'Even the losing route makes progress every play');
      assert.equal(after.plays, before.plays - p.cost);
      assert.equal(after.ladle, p.ladle);
      assert.equal(p.loses, after.phase === 'lost');
      after.filled.forEach((b, i) => assert.deepEqual(b, before.filled[i].concat(p.gains[i])));
    }
  }
  checkButtons();
  const end = state();
  assert.equal(end.phase, phase);
  assert.deepEqual(end.actions, []);
  assert.equal(qa.act('undo'), false);
  assert.deepEqual(state(), end);
  assert.equal(rewards, 2);
  assert.equal(shifts.size, 3);
  assert.equal(end.served, phase === 'won' ? 6 : 5);
  console.log(phase, route.actions.length, 'decisions.', end.summary);
}

assert.equal(state().seed, 733);
assert.equal(mount('?seed=4294967295').state().seed, 0xffffffff);
assert.equal(mount('?seed=0').state().seed, 0);
const initial = state();
for (const control of ['audio', 'deck', 'close', 'help', 'close', 'restart', 'close']) {
  click(undefined, control);
  assert.deepEqual(state(), initial);
}
const first = play(['l0']);
assert.equal(first.ladle, 0);
assert.deepEqual(first.previews.r1.gains, [[], [1, 0]]);
assert.deepEqual(play(['r1']).previews.l0.gains, [[0], []]);
assert.deepEqual(play(['l0','r1']).filled, [[0], [1, 0]]);
const unmade = state();
assert(qa.act('undo'));
assert.deepEqual(state().hand, first.hand);
assert.deepEqual(state().filled, first.filled);
assert.equal(state().plays, first.plays);
assert(!qa.act('undo'));
assert(qa.act('r1'));
assert.deepEqual(state().hand, unmade.hand);
const before = state();
assert(qa.act('refresh'));
assert(!qa.act('refresh'));
assert.equal(state().plays, before.plays);
assert.equal(state().ladle, before.ladle);
assert.notDeepEqual(state().hand, before.hand);
assert.equal(state().drawCount, before.drawCount);
checkButtons();

const shiftOne = paths.win.actions.slice(0, 6);
assert(play(shiftOne).offers.includes('0quick'));
assert(play(['r2','l0','r1','l2','l4','r3']).offers.includes('2quick'));
assert.equal(play([...shiftOne, 'lucky', 'r4']).ladle, 'wild');
assert.equal(state().previews.l2.count, 2);
assert.equal(play([...shiftOne, 'side']).previews.l1.count, 2);
assert.equal(play([...shiftOne, 'quick', 'l0']).previews.l0.cost, 0);
const double = play(paths.win.actions.slice(0, -2));
assert.equal(double.prev, 1);
assert(!qa.act('r0'));
assert(double.previews.l2.double);
assert.deepEqual(double.previews.l2.gains, [[3], []]);
const alternative = paths.loss.actions.slice(0,-2).concat('l3','l1');
assert.equal(play(alternative).phase, 'won');
replay(paths.win, 'won');
replay(paths.loss, 'lost');

// At most 18 paid plays, 6 free ones, 3 refreshes, 3 undos with 3 replays,
// and 2 upgrades. Stress different choices and compare deterministic runs.
function simulate(seed) {
  qa.reset(seed);
  let n = seed;
  const trace = [];
  for (let decision = 0; decision <= 35; decision++) {
    const s = state();
    assert.equal(s.turn, decision + 1);
    assert.equal(s.drawCount + s.used.length + s.hand.length, 12);
    checkButtons();
    trace.push([s.phase, s.stage, s.hand, s.needs, s.filled, s.ladle, s.plays]);
    if (!s.actions.length) {
      assert(['won','lost'].includes(s.phase));
      return trace;
    }
    n = (Math.imul(n, 1664525) + 1013904223) >>> 0;
    const best = Math.max(...Object.values(s.previews).map(p => p.count));
    let choices = s.actions;
    if (seed % 5 && s.phase === 'play' && best) {
      choices = choices.filter(id => s.previews[id]?.count === best);
    }
    assert(qa.act(choices[n % choices.length]));
  }
  assert.fail('Exceeded the decision bound');
}
let wins = 0;
for (let seed = 0; seed < 100; seed++) {
  const trace = simulate(seed);
  assert.deepEqual(simulate(seed), trace);
  if (trace.at(-1)[0] === 'won') wins++;
}
assert(wins > 0 && wins < 100);
assert.notDeepEqual(play(shiftOne, 1).nextOrders, play(shiftOne, 2).nextOrders);
console.log('All checks passed, including 100 repeated seeds.', wins, 'wins with mixed strategies.');
