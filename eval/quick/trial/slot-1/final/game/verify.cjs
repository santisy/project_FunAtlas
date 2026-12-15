'use strict';
const fs = require('node:fs');
const assert = require('node:assert/strict');
const path = require('node:path');
const vm = require('node:vm');
const html = fs.readFileSync(path.join(__dirname,'index.html'),'utf8');
const source = html.match(/<script id="rules">([\s\S]*?)<\/script>/)[1];
const createKitchen = vm.runInNewContext(source+'\ncreateKitchen');
const seed = 733;
const copy = s => JSON.parse(JSON.stringify(s));
const start = copy(createKitchen(seed).state());
const counts = Object.fromEntries(start.actions.map(id=>[id,0]));
const paths = {};
let prefixes = 0, wins = 0, losses = 0;
function replay(actions, value=seed) {
  const k = createKitchen(value);
  for (const action of actions) assert.equal(k.act(action),true);
  return k;
}
function check(actions, prior, move) {
  const k = replay(actions);
  const s = copy(k.state());
  prefixes++;
  assert.equal(s.stage,1);
  assert.equal(s.turn,actions.length+1);
  assert.equal(s.plays,5-actions.length);
  assert(s.summary.length && s.summary.length < 350);
  assert.deepEqual(copy(replay(actions).state()),s);
  const altered = k.state();
  altered.actions.length = 0;
  altered.cats[0].order.push('x');
  altered.cats[1].bowl.push('y');
  if(altered.cards.length) altered.cards[0].serves[0] = 'z';
  if(altered.last) altered.last.length = 0;
  assert.deepEqual(copy(k.state()),s);
  for(const bad of [null,undefined,0,false,{},[], 'replay', 'unknown', ...(!s.plays ? [...start.actions,'broth'] : [])]) {
    assert.equal(k.act(bad),false);
    assert.deepEqual(copy(k.state()),s);
  }
  if(prior) {
    assert.equal(s.spoon,move.food);
    assert.deepEqual(s.last,move.serves);
    assert.deepEqual(move.matches,s.cats.map((c,i)=>c.missing.length===prior.cats[i].missing.length-1));
    s.cats.forEach((cat,i)=>assert.deepEqual(cat.bowl,[...prior.cats[i].bowl,move.serves[i]]));
    if(s.plays) assert.deepEqual(s.cards.map(c=>c.food),prior.cards.map(c=>c.id===move.id?prior.spoon:c.food));
  }
  for(const cat of s.cats) {
    assert.equal(cat.bowl.length,actions.length);
    assert.deepEqual(cat.missing,cat.order.filter(f=>!cat.bowl.includes(f)));
  }
  const filled = s.cats.every(c=>!c.missing.length);
  if(!s.plays) {
    assert.equal(s.phase,filled?'won':'lost');
    assert.deepEqual(s.actions,[]);
    assert.deepEqual(s.cards,[]);
    assert(s.result);
    if(filled) {
      counts[actions[0]]++;
      wins++;
      paths.win ??= {seed,actions};
    } else {
      losses++;
      if(s.cats.flatMap(c=>c.missing).length===1) paths.loss ??= {seed,actions};
    }
    return;
  }
  assert(!filled);
  assert.equal(s.phase,'play');
  assert.equal(s.actions.length,4);
  assert.deepEqual(s.actions,s.cards.map(c=>c.id));
  assert.equal(new Set(s.actions).size,4);
  assert.equal(new Set([...s.cards.map(c=>c.food),s.spoon]).size,5);
  for(const [i,card] of s.cards.entries()) {
    assert.match(card.id,/^[a-z]{1,12}$/);
    assert.deepEqual(card.serves,i<2?[card.food,s.spoon]:[s.spoon,card.food]);
    assert.deepEqual(card.matches,s.cats.map((c,j)=>c.missing.includes(card.serves[j])));
    assert(card.label.includes(card.food) && card.label.includes(s.spoon));
    check([...actions,card.id],s,card);
  }
}
check([]);
const prefix = ['noodles','egg'];
const decision = copy(replay(prefix).state());
assert.deepEqual(decision.actions,['broth','noodles','cake','scallion']);
assert.deepEqual(decision.cards.map(c=>c.matches),[[true,false],[false,false],[false,true],[false,true]]);
for(const [third,phase] of [['broth','won'],['noodles','lost']]) {
  const ending = replay([...prefix,third,'cake','scallion']).state();
  assert.equal(ending.phase,phase);
  assert.equal(ending.plays,0);
  assert.equal(ending.actions.length,0);
  if(phase==='lost') assert(ending.result.includes('Miso needs Broth'));
}
assert.equal(prefixes,1365);
assert.equal(wins+losses,1024);
assert(wins && losses && Object.values(counts).every(n=>n>0));
for(const value of [0,1,42,733,4294967295]) {
  assert.deepEqual(copy(createKitchen(value).state()),start);
  assert.equal(replay(paths.win.actions,value).state().phase,'won');
  assert.equal(replay(paths.loss.actions,value).state().phase,'lost');
}
fs.writeFileSync(path.join(__dirname,'paths.json'),JSON.stringify({win:paths.win,loss:paths.loss})+'\n');
console.log({prefixes,wins,losses,winningSequencesByOpening:counts});
