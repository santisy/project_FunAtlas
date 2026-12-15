'use strict';
const fs=require('node:fs');
const assert=require('node:assert/strict');
const html=fs.readFileSync(__dirname+'/index.html','utf8');
const rules=html.split('<script id="rules">')[1].split('</script>')[0];
const scripts=[...html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)].map(m=>m[1]).join('\n');
assert(!/<(?:link|iframe|object|embed|a)\b|\son[a-z]+\s*=|\ssrc\s*=/i.test(html));
assert(!/assets\/|\b(?:fetch|eval|Worker|localStorage|sessionStorage|parent|postMessage|import|XMLHttpRequest|Math\.random)\b/.test(scripts));
assert.deepEqual([...html.matchAll(/url\("([^"]+)"\)/g)].map(m=>m[1]).sort(),
  ['assets/cards.png','assets/hero.png','assets/scene.png']);
const {createKitchen}=require('node:vm').runInNewContext(rules+';({createKitchen})');
const state=g=>JSON.parse(JSON.stringify(g.state()));
function replay(seed,actions) {
  const g=createKitchen(seed);
  for(const a of actions) assert.equal(g.act(a),true,a);
  return state(g);
}
const paths=require('./paths.json');
for (const [key,phase] of [['win','won'],['loss','lost']]) {
  const {seed,actions}=paths[key];
  const game=createKitchen(seed);
  assert.equal(seed,733);
  const shifts=new Set();
  let rewards=0;
  for (const a of actions) {
    const before=state(game);
    assert.equal(game.act('invalid'),false);
    assert.deepEqual(before,state(game));
    assert(before.actions.includes(a));
    if(before.phase==='play') shifts.add(before.stage);
    if(a.startsWith('pair')) {
      assert.equal(before.phase,'reward');
      rewards++;
    }
    assert.equal(game.act(a),true);
    const after=state(game);
    assert.equal(after.turn,before.turn+1);
    if(a.startsWith('cook')) {
      assert.equal(after.plays,before.plays-1);
      assert.deepEqual(after.progress,before.previews[a[4]].after);
    }
    if(a.startsWith('pair')) assert.equal(after.deck[a[4]].length,2);
  }
  const end=state(game);
  assert.deepEqual([...shifts],[1,2,3]);
  assert.equal(rewards,2);
  assert.equal(end.phase,phase);
  assert.deepEqual(end.actions,[]);
  assert.equal(game.act('undo'),false);
  assert.deepEqual(end,replay(seed,actions));
  console.log(key,end.turn-1,'actions',end.summary);
}
let game=createKitchen();
const initial=state(game);
game.act('cook0');
game.act('cook1');
assert.deepEqual(state(game).progress,[1,2]);
assert.deepEqual(state(game).last.echo,[0,1]);
game.act('undo');
assert.deepEqual(state(game).progress,[1,0]);
assert(!game.act('undo'));
const hand=state(game).hand;
game.act('refresh');
assert.equal(state(game).hand.filter(id=>!hand.includes(id)).length,2);
assert(!game.act('refresh'));
assert.equal(state(game).plays,6);
const reward=paths.win.actions.slice(0,6);
const oldOffers=replay(733,reward).offers;
const revised=replay(733,reward.concat('reroll'));
assert(!revised.reroll);
assert(revised.offers.every(pair=>!oldOffers.some(c=>String(c)===String(pair))));
assert.notDeepEqual(state(createKitchen(123)).orders,initial.orders);
assert.equal(replay(733,[3,2,4,5,3,2,4].map(n=>'cook'+n)).phase,'lost');

// Two legitimate openings, with different ways to prepare both bowls.
const other=replay(733,[1,0,2,4,1,5,3].map(id=>'cook'+id));
assert.equal(other.phase,'reward');
assert.notDeepEqual(other.offers,oldOffers);
assert.equal(other.offers[0][1],1);
assert.equal(oldOffers[0][1],0);
assert.equal(other.plays,0);
assert.equal(replay(733,reward).plays,1);
assert.equal(replay(733,paths.loss.actions).reason,'split');
assert.equal(replay(733,paths.win.actions).served,6);
const prefix=paths.win.actions.slice(0,18);
assert.deepEqual(prefix,paths.loss.actions.slice(0,18));
const finalCombo=replay(733,prefix);
assert.deepEqual(finalCombo.last.gain,[3,1]);
assert.deepEqual(finalCombo.last.echo,[1,0]);
assert.equal(finalCombo.previews[5].danger,'split');
assert.deepEqual(finalCombo.previews[2].gain,[0,0]);
assert.deepEqual(finalCombo.previews[0].gain,[0,0]);
assert.deepEqual(finalCombo.previews[2].setups,[{next:1,after:[4,4],echo:[0,1]}]);
assert.deepEqual(finalCombo.previews[0].setups,[]);
const prepared=replay(733,prefix.concat('cook2'));
assert.equal(prepared.plays,2);
assert.deepEqual(prepared.progress,[4,2]);
assert.deepEqual(prepared.previews[1].echo,[0,1]);
assert.deepEqual(prepared.previews[1].gain,[0,2]);

// Exhaust this one decision, including all possible timings of refresh.
function canFinish(seq){
  const s=replay(733,seq);
  return s.phase==='won'||s.actions.some(a=>a!=='undo'&&canFinish(seq.concat(a)));
}
assert(!canFinish(prefix.concat('cook0')));
assert(canFinish(prefix.concat('cook2')));
assert(canFinish(prefix.concat('cook1')));
assert.equal(replay(733,prefix.concat('cook0','undo','cook2','cook1','cook5')).phase,'won');
const lastPlay=prefix.concat('refresh','cook1','cook2');
assert.deepEqual(replay(733,lastPlay).progress,[4,4]);
assert.equal(replay(733,lastPlay.concat('cook5')).phase,'won');
assert.equal(replay(733,lastPlay.concat('cook3')).reason,'empty');
const original=prefix.slice(0,16).concat('cook4','cook3');
assert.equal(replay(733,original.concat('cook1','cook2','cook5')).phase,'won');
assert.equal(replay(733,original.concat('cook5')).phase,'lost');
for(const a of initial.actions){
  const undone=replay(733,[a,'undo']);
  for(const k of ['progress','plays','hand','refresh','ladle','opener','served']) assert.deepEqual(undone[k],initial[k]);
  assert.equal(undone.undo,false);
}
assert.deepEqual(replay(-1,[]),replay(4294967295,[]));
assert.deepEqual(replay(4294967296,[]),replay(0,[]));

// Run the page's real adapter with a minimal document and compare it with
// the rules. The Chromium previews cover rendering and visible geometry.
const view=html.split('<script id="view">')[1].split('</script>')[0];
const listeners={},elements={};
const document={
  getElementById(id){return elements[id]??={innerHTML:'',querySelectorAll:()=>[],querySelector:()=>({focus(){}}),focus(){}};},
  querySelector(){return this.getElementById('stub');},
  addEventListener(key,f){listeners[key]=f;}
};
const window={};
require('node:vm').runInNewContext(rules+'\n'+view,{window,document,URLSearchParams,location:{search:'?seed=733'}});
const qa=window.gameQA;
assert.deepEqual(state(qa),initial);
function buttons(){
  const tags=elements.screen.innerHTML.match(/<button[^>]+data-action="[^"]+"[^>]*>/g)||[];
  return tags.map(t=>{
    assert(!t.includes(' disabled'));
    assert.match(t,/aria-label="[^"]{12,}"/);
    return t.match(/data-action="([^"]+)"/)[1];
  });
}
function click(dataset) {
  listeners.click({target:{closest:()=>({dataset})}});
}
function show(seq){
  qa.reset(733);
  for(const a of seq)assert(qa.act(a));
  assert.deepEqual(buttons(),state(qa).actions);
  return elements.screen.innerHTML;
}
const step19=show(prefix);
for(const line of ['Prep for Yuki','Ladle only','Too early!','I’ll wait for Yuki!','Broth also adds Egg for Yuki'])
  assert(step19.includes(line));
assert.match(show(prefix.concat('cook0')),/Undo<\/b> will return the card/);
assert.match(show(prefix.concat('cook2')),/Broth also adds Egg/);
assert.match(show(lastPlay.concat('cook3')),/Both cats still wanted Chili\. Your last play was Fish cake/);
click({ui:'retry'});
assert.deepEqual(state(qa),initial);
click({ui:'new'});
assert.deepEqual(state(qa),state(createKitchen(734)));
assert.match(show(lastPlay.concat('cook5')),/Six bowls by midnight/);
for(const key of ['win','loss']){
  const g=createKitchen(733);
  qa.reset(733);
  for(const a of paths[key].actions){
    const before=state(qa);
    assert.deepEqual(buttons(),before.actions);
    assert.equal(qa.act('bogus'),false);
    assert.deepEqual(before,state(qa));
    click({action:a});
    assert(g.act(a));
    assert.deepEqual(state(qa),state(g));
  }
  assert.deepEqual(buttons(),[]);
}
qa.reset(733);
for(const id of ['help','deck','restart','sound']){
  click({ui:id});
  click({ui:'close'});
  assert.deepEqual(state(qa),initial);
}
listeners.keydown({key:'1'});
assert.deepEqual(state(qa),replay(733,['cook0']));
listeners.keydown({key:'u'});
assert.deepEqual(state(qa),replay(733,['cook0','undo']));

// Exercise deterministic runs using only public previews. At most 20 cooks,
// 3 free hand swaps, 3 undos with their 3 extra moves, and 4 draft actions.
let generator=128;
const random=n=>((generator=(Math.imul(generator,1664525)+1013904223)>>>0)%n);
let longest=0,plans=0;
for(let seed=0;seed<128;seed++){
  qa.reset(seed);
  let current=state(qa);
  const trace=[];
  for(let i=0;i<2;i++) assert(current.hand.includes(current.orders[i][0]));
  while(current.actions.length){
    assert(trace.length<33);
    assert.deepEqual(buttons(),current.actions);
    const {actions,phase,previews}=current;
    for (const [id,p] of Object.entries(previews)){
      for (const plan of p.setups){
        assert(current.hand.includes(plan.next));
        assert(p.gain.every(n=>n===0));
        const follow=replay(seed,trace.concat('cook'+id,'cook'+plan.next));
        assert.notEqual(follow.phase,'lost');
        assert.deepEqual(follow.progress,plan.after);
        assert.deepEqual(follow.last.echo,plan.echo);
        assert(plan.echo.some(Boolean));
        plans++;
      }
    }
    const valued=actions.filter(a=>a.startsWith('cook')&&previews[a[4]].gain.some(Boolean)&&!previews[a[4]].danger);
    const candidates=phase==='reward'||random(7)===0 ? actions : valued.length?valued:
      current.refresh?['refresh']:actions;
    const a=candidates[random(candidates.length)];
    assert.equal(qa.act(a),true);
    trace.push(a);
    const next=state(qa);
    assert.equal(next.turn,current.turn+1);
    assert(next.stage>=current.stage && next.stage<=3);
    if(a==='refresh') {
      assert.deepEqual(current.hand.filter(i=>!next.hand.includes(i)).sort(),current.swapOut);
      assert.equal(next.plays,current.plays);
    }
    current=next;
  }
  assert(['won','lost'].includes(current.phase));
  assert.deepEqual(replay(seed,trace),current);
  longest=Math.max(longest,trace.length);
}
assert(plans>0);
console.log('All checks passed. Verified',plans,'ladle setups. Longest of 128 sampled runs:',longest);
