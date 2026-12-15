'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const html = fs.readFileSync(path.join(__dirname, 'index.html'), 'utf8');
const source = html.match(/<script id="rules">([\s\S]+?)<\/script>/)[1];
const createKitchen = vm.runInNewContext(source + '\ncreateKitchen');
const seed = 733;
const initial = ['egg','fish','greens','chili'];
const recipes = [['egg','egg','greens','chili'], ['fish','fish','greens','chili']];
// Both examples start at the same third-play decision.
const prefix = ['egg','greens'];
const paths = {
  win:{seed,actions:[...prefix,'fish','egg','chili']},
  loss:{seed,actions:[...prefix,'egg','chili','greens']}
};
const wins = Object.fromEntries(initial.map(x => [x,0]));
let prefixes=0, losses=0;
const copy = obj => JSON.parse(JSON.stringify(obj));

function replay(actions, s=seed) {
  const engine = createKitchen(s);
  for (const id of actions) assert.equal(engine.act(id),true);
  return engine;
}
function check(actions, row, served) {
  prefixes++;
  const engine = replay(actions);
  const snapshot = engine.state(), s = copy(snapshot);
  assert.deepEqual(s,copy(replay(actions).state()));
  assert.equal(s.stage,1);
  assert.equal(s.turn, actions.length+1);
  assert.equal(s.plays, 5-actions.length);
  assert.ok(s.summary.length && s.summary.includes('Miso') && s.summary.includes('Nori'));
  assert.deepEqual(s.row,row);
  const complete = recipes.map((order,i) => {
    const cat = s.orders[i];
    assert.deepEqual(cat.order,order);
    assert.deepEqual(cat.served,served[i]);
    const counts = Object.create(null);
    for (const id of served[i]) counts[id]=(counts[id]||0)+1;
    const filled = order.map(id => counts[id]-- > 0);
    assert.deepEqual(cat.filled,filled);
    assert.deepEqual(cat.missing,order.filter((id,k)=>!filled[k]));
    return filled.every(Boolean);
  }).every(Boolean);
  const end = actions.length===5;
  assert.equal(s.phase,end?(complete?'won':'lost'):'play');
  assert.deepEqual(s.actions,end?[]:row);
  assert.equal(s.actions.length,new Set(s.actions).size);
  assert.deepEqual(s.cards.map(c=>c.id),s.actions);
  snapshot.actions.length=0;
  snapshot.row[0]='bad';
  snapshot.orders[0].order[0]='bad';
  snapshot.orders[1].served.push('bad');
  snapshot.names.egg='bad';
  if(!end)snapshot.cards[0].label='';
  assert.deepEqual(copy(engine.state()),s);
  for (const id of [null,undefined,1,{},['egg'],'','bad','__proto__','Egg',...(end?initial:[])]) {
    assert.equal(engine.act(id),false);
    assert.deepEqual(copy(engine.state()),s);
  }
  if(end){
    assert.ok(s.reason.length);
    if(complete)wins[actions[0]]++;
    else losses++;
    return;
  }
  assert.ok(!complete);
  assert.ok(s.actions.length>=3 && s.actions.length<=5);
  s.actions.forEach((id,i)=>{
    assert.match(id,/^[a-z0-9_-]{1,12}$/);
    const j=(i+1)%row.length, partner=row[j], preview=s.cards[i];
    assert.equal(preview.miso,id);
    assert.equal(preview.nori,partner);
    assert.ok(preview.label.includes(s.names[id]) && preview.label.includes(s.names[partner]));
    const nextOrders=copy(replay([...actions,id]).state()).orders;
    const extras=nextOrders.filter((cat,i)=>cat.extra.length>s.orders[i].extra.length);
    const over=extras.filter(cat=>cat.extra.length>1);
    assert.equal(preview.overLimit,over.length>0);
    assert.equal(Boolean(preview.notice),extras.length>0);
    const marked=over.length?over:extras;
    if(marked.length)assert.ok(preview.notice.endsWith(marked.length===2?'both':marked[0].name));
    const next=row.slice();
    [next[i],next[j]]=[partner,id];
    check([...actions,id],next,[[...served[0],id],[...served[1],partner]]);
  });
}
check([], initial, [[],[]]);
const decision = copy(replay(prefix).state());
assert.equal(decision.turn,3);
assert.deepEqual(decision.cards.map(c=>[c.id,c.notice]),[
  ['fish','Extra for both'],['egg','Extra for Nori'],['chili',''],['greens','Extra for Miso']
]);
assert.equal(replay([...prefix,'egg']).state().cards.find(c=>c.id==='chili').notice,'Too many for Nori');
assert.match(replay(paths.loss.actions).state().reason,/Nori still needs Scallion/);
assert.match(replay(paths.win.actions).state().reason,/Both bowls are complete/);
assert.equal(prefixes,1365);
assert.ok(losses>0 && Object.values(wins).every(n=>n>0));
assert.equal(losses+Object.values(wins).reduce((a,b)=>a+b),1024);
for (const n of [0,1,733,2147483648,4294967295]) {
  assert.equal(replay(paths.win.actions,n).state().phase,'won');
  assert.equal(replay(paths.loss.actions,n).state().phase,'lost');
}
fs.writeFileSync(path.join(__dirname,'paths.json'), JSON.stringify(paths,null,2)+'\n');
console.log({prefixes,wins,losses});
