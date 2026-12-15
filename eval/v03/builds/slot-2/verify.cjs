#!/usr/bin/env node
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const paths = require('./paths.json');

// Instantiate the exact inline rules engine used by the buttons and gameQA.
const html = fs.readFileSync(path.join(__dirname,'index.html'),'utf8');
const source = html.match(/<script id="rules">([\s\S]+?)<\/script>/)[1];
const createRun = Function(source + '\nreturn createRun;')();
const game = createRun(733);
const opening = game.state();

function rejected(action) {
  const before = game.state();
  assert.equal(game.act(action), false);
  assert.deepEqual(game.state(), before);
}
function checkState(s) {
  assert.ok(s.turn >= 1 && s.stage >= 1 && s.stage <= 3);
  assert.ok(s.energy >= 0 && s.energy <= 3);
  assert.ok(s.light >= 0 && s.light <= s.maxLight);
  assert.ok(s.steps >= 0 && s.steps <= s.goal);
  assert.deepEqual([...s.hand.filter(Boolean),...s.draw,...s.discard].sort(), [...s.deck].sort());
  assert.equal(new Set(s.actions).size, s.actions.length);
  if (s.phase === 'play') {
    const legal = s.hand.flatMap((id,i) => id && game.cards[id].cost <= s.energy ? ['p'+(i+1)] : []);
    assert.deepEqual(s.actions,[...legal,'end']);
  } else if (s.phase === 'reward') {
    assert.equal(s.steps,s.goal);
    assert.equal(s.offers.length,3);
    assert.deepEqual(s.actions,s.offers.map(id=>'get-'+id));
  } else {
    assert.deepEqual(s.actions,[]);
  }
}
function move(action) {
  const before = game.state();
  assert.ok(before.actions.includes(action), 'unexpected action '+action+' on turn '+before.turn);
  assert.equal(game.act(action), true);
  const after = game.state();
  checkState(after);
  if (action === 'end' && after.phase === 'play' || before.phase === 'reward') {
    assert.equal(after.energy,3);
    assert.equal(after.ward,0);
    assert.equal(after.boost,0);
    assert.equal(after.hand.length,5);
    assert.ok(after.hand.filter(id=>game.cards[id].move).length >= 2);
  }
  if (before.phase === 'reward') {
    assert.equal(after.stage,before.stage+1);
    assert.equal(after.light,before.light);
    assert.equal(after.deck.length,before.deck.length+2);
    assert.equal(after.hand[0],action.slice(4));
    assert.equal(after.deck.filter(id=>id===after.hand[0]).length,2);
  }
  return after;
}
checkState(opening);
for (const bad of [null,0,{},'P1','p6','get-leap','reset','help']) rejected(bad);
game.state().deck.length=0;
game.state().hand[0]=null;
assert.deepEqual(game.state(),opening);

move('p1');
rejected('p1');
assert.equal(game.distance('dash'),11);
assert.equal(move('p2').steps,13);
rejected('p3');
assert.equal(move('end').light,11);
game.reset(733);
assert.deepEqual(game.state(),opening);

move('p1');
move('p3');
assert.equal(game.distance('bloom'),9);
assert.equal(move('p5').steps,11);
assert.equal(game.state().boost,0);
assert.equal(move('end').light,16);
game.reset(733);
assert.equal(move('p5').steps,3);
move('p3');
assert.equal(game.state().steps,3);
assert.equal(move('p4').light,20);
assert.ok(game.state().hand[3]);

// A free Map drawn at zero energy must remain playable.
game.reset(733);
paths.win.actions.slice(0,13).forEach(move);
assert.equal(game.state().energy,0);
assert.deepEqual(game.state().actions,['p5','end']);
assert.equal(game.state().damage,2);
assert.equal(move('p5').damage,1);
assert.equal(move('end').light,19);
console.log('Opening choices, order, cost, healing, free draws and Ward passed.');

for (const [name,outcome] of [['win','won'],['loss','lost']]) {
  const {seed,actions}=paths[name];
  game.reset(seed);
  const trace=actions.map(action=>{
    rejected('illegal');
    const next=move(action);
    if (next.phase==='reward') rejected('end');
    return next;
  });
  assert.equal(game.state().phase,outcome);
  if (name==='win') {
    assert.equal(game.state().stage,3);
    assert.equal(game.state().deck.length,16);
    assert.equal(game.state().steps,game.state().goal);
    assert.ok(game.state().light>0);
  } else assert.equal(game.state().light,0);
  rejected('end');
  rejected('p1');
  game.reset(seed);
  assert.deepEqual(game.state(),opening);
  assert.deepEqual(actions.map(move), trace);
  console.log(name,actions.length,'moves, replay and restart passed.');
}

// Exercise repeated reshuffles, both unsigned extremes and every reward.
const seen = new Set();
for (const seed of [0xffffffff,...Array.from({length:128},(_,i)=>i)]) {
  game.reset(seed);
  assert.equal(game.state().seed,seed);
  let count=0;
  while(game.state().actions.length){
    assert.ok(++count<240);
    const s=game.state();
    if(s.phase==='reward'){
      const gift=s.actions[seed % 3];
      seen.add(gift);
      move(gift);
    } else move(s.actions[0]);
  }
}
assert.equal(seen.size,6);
console.log('129 more runs passed, including all six gifts.');
