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
        innerHTML: '', querySelectorAll: () => [], focus() {},
        classList: new Set(),
        setAttribute(name,value) { this[name] = value; },
        getAttribute(name) { return this[name]; },
      });
    }
    return nodes.get(id);
  }
  const document = {
    getElementById: get,
    querySelector: get, querySelectorAll: () => [],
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
  function peek(index) {
    const target = get('art' + index);
    target.dataset.peek = String(index);
    listeners.click({target: {closest: () => target}});
    return get('.hint').innerHTML;
  }
  function key(code, key, shiftKey = false) {
    listeners.keydown({code, key, shiftKey, preventDefault() {}});
  }
  return {qa, state: () => structuredClone(qa.state()), click, markup, peek, key,
    html: () => get('counter').innerHTML};
}
const {qa, state, markup, click, peek, key, html} = mount();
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
  for (const [action, p] of Object.entries(s.previews)) {
    const button = html().split('data-action="' + action + '"')[1].split('</button>')[0];
    assert(button.includes('<strong>+' + p.gains[p.side].length + '</strong>'));
    assert(button.includes(p.cost ? 'one play' : 'for free'));
    assert.equal(p.count, p.gains.flat().length);
  }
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
  assert(html().includes('id="again"') && html().includes('id="new"'));
  click(undefined, 'again');
  assert.deepEqual(state(), initial);
  click(undefined, 'new');
  assert.equal(state().seed, 734);
  assert.equal(state().turn, 1);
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
assert.match(html(), /Finish both bowls/);
assert.match(html(), /Tap a name/);
assert.match(peek(0), /Noodles · 1 play/);
assert.deepEqual(state(), initial);
key('Digit1', '1');
key('Digit3', '#', true);
assert.deepEqual(state().filled, [[0],[2,0]]);
key('KeyU','u');
assert.deepEqual(state().filled, [[0],[]]);
key('KeyR','r');
assert(!state().actions.includes('refresh'));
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
// Lucky grants the immediate extra scoop only when opening the shift.
const lucky = [...shiftOne, 'lucky'];
assert.deepEqual(play(lucky).previews.r4.gains, [[],[4,1]]);
assert.deepEqual(play([...lucky, 'l2']).previews.r4.gains, [[],[4]]);
assert.deepEqual(play([...lucky, 'l0']).previews.r4.gains, [[],[4,2]]);
assert.equal(play([...lucky, 'r4']).ladle, 'wild');
assert.deepEqual(state().filled, [[],[4,1]]);
assert.equal(state().previews.l2.count, 2);
assert.equal(play([...shiftOne, 'side']).previews.l1.count, 2);
assert.equal(play([...shiftOne, 'quick', 'l0']).previews.l0.cost, 0);
const double = play(paths.win.actions.slice(0, -2));
assert.equal(double.prev, 1);
assert(!qa.act('r0'));
assert(double.previews.l2.double);
assert.deepEqual(double.previews.l2.gains, [[3], []]);
// Both choices give Dot two items. Only the Shared card also serves Yuki.
const fork = paths.loss.actions.slice(0,-2);
const beforeFork = play(fork);
assert.deepEqual(beforeFork.previews.l3.gains, [[3,2],[0]]);
assert.deepEqual(beforeFork.previews.l1.gains, [[5,2],[]]);
assert.equal(beforeFork.previews.l3.nextSide, 0);
assert.equal(beforeFork.previews.l1.nextSide, 1);
assert.match(html(), /Yuki \+1/);
assert.match(peek(3), /Dot goes next/);
assert.match(peek(1), /Yuki goes next/);
assert.deepEqual(state(), beforeFork);
click('l1');
assert(Object.values(state().previews).every(p => p.loses));
assert.match(html(), /Undo or refresh/);
click('undo');
assert.deepEqual(state().previews, beforeFork.previews);
click('l3');
assert.match(html(), /Dot goes again/);
assert.equal(state().filled[1].length, 4);
click('l1');
assert.equal(state().phase, 'won');
const alternative = fork.concat('l3','l1');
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

// Optional policy comparison. Ignore future cards. Always choose the same
// upgrade, prefer the biggest immediate gain and break ties deterministically.
if (process.argv.includes('--balance')) {
  const rules = vm.runInNewContext(scripts[0] + ';({start,move,predict,actions})');
  for (const method of ['quick','side','lucky']) {
    let total = 0;
    for (let seed = 0; seed < 300; seed++) {
      const game = rules.start(seed);
      let n = seed;
      while (game.phase === 'play' || game.phase === 'reward') {
        assert(game.turn <= 35);
        if (game.phase === 'reward') {
          assert(rules.move(game,method));
          continue;
        }
        const cards = rules.actions(game).filter(id => /^[lr]\d$/.test(id));
        const counts = cards.map(id => rules.predict(game,id).count);
        const best = Math.max(...counts);
        const ties = cards.filter((id,i) => counts[i] === best);
        n = (Math.imul(n,1664525) + 1013904223) >>> 0;
        assert(rules.move(game, !best && game.canRefresh ? 'refresh' : ties[n % ties.length]));
      }
      if (game.phase === 'won') total++;
    }
    console.log(method, total, 'wins in 300 seeds');
  }
}
