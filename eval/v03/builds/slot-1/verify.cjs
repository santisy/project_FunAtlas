#!/usr/bin/env node
'use strict';

const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const read = name => fs.readFileSync(path.join(__dirname, name), 'utf8');
const paths = JSON.parse(read('paths.json'));
const html = read('index.html');
const rules = html.match(/<script id="rules">([\s\S]+?)<\/script>/)[1];
// Use the exact engine used in the page. No DOM, simulated timers or parallel rule set.
const {createRun, CARDS, MAX_LIGHT, REST} =
  Function(rules + '\nreturn {createRun, CARDS, MAX_LIGHT, REST}')();

function step(run, action) {
  const before = run.state();
  assert.ok(before.actions.includes(action), 'Missing action ' + action);
  assert.equal(run.act(action), true);
  const s = run.state();
  assert.ok(s.light >= 0 && s.light <= MAX_LIGHT && s.energy >= 0);
  assert.ok(s.stage >= 1 && s.stage <= 3 && s.turn >= 1);
  assert.ok(s.steps >= 0 && s.steps <= s.goal);
  assert.deepEqual([...s.hand,...s.draw,...s.discard].sort((a,b)=>a-b),
    Array.from({length:12},(_,i)=>i), 'Lost or duplicated a physical card');
  assert.equal(new Set(s.actions).size, s.actions.length);
  if(s.phase === 'play'){
    const affordable = s.hand.filter(id => CARDS[s.deck[id]].cost <= s.energy);
    assert.deepEqual(s.actions,[...affordable.map(id=>'c'+id),'end']);
    if(s.turn !== before.turn){
      assert.equal(s.hand.length,5);
      assert.equal(s.energy,3);
      assert.equal(s.guard,0);
      assert.equal(s.wind,false);
      assert.ok(affordable.some(id=>CARDS[s.deck[id]].move), 'Empty turn');
    }
  } else if (s.phase === 'reward') {
    assert.equal(s.actions.length,3);
    assert.equal(s.steps,s.goal);
    assert.equal(s.light,before.light);
  } else {
    assert.deepEqual(s.actions,[]);
  }
  if(before.phase === 'reward'){
    const old = Number(action.slice(1));
    assert.equal(s.stage,before.stage+1);
    assert.equal(s.light,Math.min(before.light+REST,MAX_LIGHT));
    assert.equal(s.deck.filter(id=>id===old+6).length,2);
    assert.ok(!s.deck.includes(old));
    assert.ok(s.hand.some(id=>s.deck[id]===old+6));
    assert.equal(s.steps,0);
  }
  if(action === 'end') assert.equal(s.light,Math.max(0,before.light-before.loss));
  return s;
}

function reject(run, action) {
  const before = run.state();
  assert.equal(run.act(action),false);
  assert.deepEqual(run.state(),before);
}
function replay({seed,actions}, phase) {
  const run = createRun(seed);
  const history = [run.state()];
  for(const action of actions){
    reject(run,'!');
    history.push(step(run, action));
  }
  assert.equal(run.state().phase,phase);
  for(const action of ['c0','end','u1',null]) reject(run,action);
  run.reset(seed);
  assert.deepEqual(run.state(),history[0]);
  return history;
}

for(const [key,phase] of [['win','won'],['loss','lost']]){
  const history = replay(paths[key],phase);
  const last = history.at(-1);
  if(key==='win'){
    assert.equal(last.stage,3);
    assert.equal(last.steps,last.goal);
    assert.ok(last.light>0);
  } else assert.equal(last.light,0);
  assert.deepEqual(replay(paths[key],phase),history);
  console.log(phase, 'on turn',last.turn,'at gate',last.stage,'in',paths[key].actions.length,'actions');
}

// Restart with the same unsigned seed. Check snapshots are independent.
let run = createRun(733);
const start = run.state();
const copy = run.state();
copy.hand.length=copy.actions.length=copy.deck.length=0;
assert.deepEqual(run.state(),start);
step(run,'c0');
step(run,'end');
run.reset(733);
assert.deepEqual(run.state(),start);
assert.deepEqual(createRun(-1).state(),createRun(4294967295).state());

// Exactly enough energy to dash after Tailwind, one short if we guard too.
step(run,'c0');
assert.equal(step(run,'c3').steps,15);
assert.equal(run.state().energy,0);
step(run,'c5');
assert.equal(step(run,'end').light,MAX_LIGHT-2);
run = createRun(733);
step(run,'c0');
step(run,'c1');
reject(run,'c3');
reject(run,'c1');
assert.ok(run.state().wind);
assert.equal(step(run,'c2').steps,11);
assert.equal(step(run,'end').light,MAX_LIGHT);
run = createRun(733);
step(run,'c0');
assert.equal(step(run,'c2').steps,5);
assert.equal(step(run,'c1').steps,5);

// Explore more shuffles, including discard recycling, without random tests.
let draws = 0, shuffles = 0;
for(let seed=0;seed<256;seed++){
  const game = createRun(seed);
  const other = createRun(seed);
  let s = game.state();
  assert.deepEqual(s.hand.slice(0,4),[0,1,2,3]);
  let count=0;
  while(s.actions.length){
    assert.ok(++count < 200);
    const id = (seed+count*17)%Math.max(1,s.actions.length-1);
    const action = s.actions[id];
    const was = s;
    s=step(game,action);
    if(action==='end' && was.draw.length<5 && s.phase==='play') shuffles++;
    if(action[0]==='c' && CARDS[was.deck[Number(action.slice(1))]].draw){
      assert.equal(s.hand.length,was.hand.length);
      assert.equal(s.draw.length, (was.draw.length||was.discard.length)-1);
      draws++;
    }
    assert.equal(other.act(action),true);
    assert.deepEqual(s,other.state());
  }
}
assert.ok(draws>0 && shuffles>0);
console.log('Restart, combos, upgrades, illegal actions and 256 paired replays passed.');
console.log(draws,'card draws and',shuffles,'turns with a reshuffle checked.');
