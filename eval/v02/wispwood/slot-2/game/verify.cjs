#!/usr/bin/env node
'use strict';
// Run the exact inline rule engine with no DOM, timers, browser or packages.
const {readFileSync}=require('node:fs');
const {join}=require('node:path');
const assert=require('node:assert/strict');
const read=file=>readFileSync(join(__dirname,file),'utf8');
const html=read('index.html');
const source=html.match(/<script id="rules">([\s\S]*?)<\/script>/)[1];
const {createGame,CARDS}=Function(source+';return {createGame,CARDS}')();
const paths=JSON.parse(read('paths.json'));
const game=createGame();
const {act,reset,state}=game;

function play(...ids) {
  for (const id of ids) {
    assert(state().actions.includes(id),'Unavailable '+id);
    assert.equal(act(id),true);
  }
  return state();
}
function illegal(id){
  const before=state();
  assert.equal(act(id),false);
  assert.deepEqual(state(),before);
}
function check(s) {
  assert(s.stage>=1 && s.stage<=3 && s.turn>0);
  assert(s.steps>=0 && s.steps<=s.target);
  assert(s.energy>=0 && s.energy<=3 && s.light>=0 && s.light<=18);
  assert.equal(s.deck.length,s.stage+9);
  assert.equal(s.hand.length,5);
  assert.deepEqual([...s.hand,...s.draw,...s.discard].sort(),s.deck.slice().sort());
  if(s.phase==='play'){
    const expected=s.hand.flatMap((k,i)=>{
      const c=CARDS[k];
      return s.used[i] || c.cost>s.energy || c.pay>=s.light ? [] : ['c'+(i+1)];
    });
    assert.deepEqual(s.actions,[...expected,'end']);
    if(!s.used.some(Boolean))assert(expected.length>0);
  } else if(s.phase==='reward'){
    assert.equal(s.steps,s.target);
    assert.equal(new Set(s.offers).size,3);
    assert(s.offers.every(k=>!s.deck.includes(k)));
    assert.deepEqual(s.actions,s.offers.map(k=>'take-'+k));
  } else {
    assert.deepEqual(s.actions,[]);
    assert(s.phase==='won'?s.stage===3&&s.steps===s.target&&s.light>0:s.phase==='lost'&&s.light===0);
  }
}

reset(733);
const opening=state();
assert.deepEqual(opening.hand,['wind','wick','moon','boot','map']);
assert.equal(play('c1','c4').steps,13);
assert.deepEqual(state().actions,['end']);
illegal('c4');
assert.equal(play('end').light,14);
reset(733);
assert.deepEqual(state(),opening);
assert.equal(play('c4','c1').steps,10);
assert.equal(play('end').tailwind,0);
reset(733);
play('c3','c1');
illegal('c4'); // Three cards would require four energy.
assert.equal(play('c5').steps,11);
assert.equal(state().ward,5);
assert.equal(play('end').light,18);
assert.equal(state().ward,0);
assert.equal(state().draw.length,0);
assert.equal(play('c1').hand[0],'wick'); // Draw across the shuffle boundary.
assert.equal(state().energy,3);
assert.deepEqual(state().discard,['bloom']);
assert.equal(play('c1').light,18);
reset(733);
assert.equal(play('end','end','end','end').phase,'lost'); // Damage equals remaining Light.
illegal('end');
reset(733);
assert.deepEqual(state(),opening);
state().deck.length=0;
assert.deepEqual(state(),opening);
console.log('Order, bonuses, costs, ward, reshuffle, loss at zero, restart and snapshots passed.');

for(const [name,path] of Object.entries(paths)){
  const twin=createGame();
  reset(path.seed);
  twin.reset(path.seed);
  for (const action of path.actions) {
    const before=state();
    check(before);
    illegal('nope');
    illegal(null);
    const next=play(action);
    assert(twin.act(action));
    assert.deepEqual(next,twin.state());
    if(before.phase==='reward'){
      const gift=action.slice(5);
      assert.equal(next.deck.at(-1),gift);
      assert.equal(next.hand[0],gift);
      assert.equal(next.turn,1);
      assert(next.hand.some(k=>CARDS[k].ward>=4));
      assert.equal(next.light,before.light);
    }
  }
  const result=state();
  check(result);
  if(name==='loss'){
    assert.equal(result.stage,3);
    assert.equal(result.target-result.steps,1);
  }
  assert.equal(result.phase,name==='win'?'won':'lost');
  for(const a of ['end','c1','take-ice'])illegal(a);
  reset(path.seed);
  assert.deepEqual(state(),opening);
  console.log(name+' replay passed in '+path.actions.length+' actions, '+result.totalTurns+' turns.');
}

// Stress the starter, shuffle, offers and terminal conditions with repeatable legal moves.
const seen=new Set();
for(const seed of [...Array(512).keys(),0xffffffff,0x80000000]){
  reset(seed);
  assert.equal(state().seed,seed);
  assert.equal(state().hand[0],'wind');
  assert.equal(state().hand[3],'boot');
  let n=0;
  while(state().actions.length){
    const s=state();
    check(s);
    assert(++n<200);
    const count=s.phase==='reward'?3:Math.max(1,s.actions.length-1);
    const a=s.actions[((seed+19)*17+n*31)%count];
    if (s.phase==='reward')seen.add(a);
    play(a);
  }
  check(state());
}
assert.equal(seen.size,6);
console.log('514 seeded runs passed, including all gifts and unsigned seed boundaries.');
