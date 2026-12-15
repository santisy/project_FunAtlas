/* Search for constructive win witnesses without reading either maker's solution file.
   A failed search means the budget was exhausted or no route was found. */
"use strict";
const fs=require("node:fs");
const vm=require("node:vm");
const assert=require("node:assert/strict");
const {createHash}=require("node:crypto");
const hash=value=>createHash("sha256").update(value).digest("hex");
const html=fs.readFileSync("/game/index.html","utf8");
const rules=html.match(/<script id="rules">([\s\S]*?)<\/script>/)[1];
const create=vm.runInNewContext(rules+`
;typeof createKitchen==="function" ? createKitchen : seed=>{
  const game=start(seed);
  return {act:id=>move(game,id),state:()=>snapshot(game)};
}`,{}, {timeout:1000});

const after=(seed,path)=>{
  const game=create(seed);
  for(const id of path)assert.equal(game.act(id),true,"Route rejected "+id);
  return game.state();
};
const total=a=>a.reduce((t,n)=>t+n,0);
function order(s){
  if(s.phase==="reward"){
    const bonus=id=>{
      if(id==="quick")return 3;
      if(id==="twin")return 2;
      if(id==="reroll")return -1;
      const card=s.offers.find(c=>"pair"+c[0]===id);
      if(!card)return 0;
      return total(s.nextOrders.map(line=>Number(line.join("").includes(card.join("")))));
    };
    return [...s.actions].sort((a,b)=>bonus(b)-bonus(a));
  }
  const weight=id=>{
    if(id==="refresh")return -0.2;
    const m=s.previews[id]??s.previews[Number(id.slice(4))];
    if(!m)return 0;
    if(m.danger||m.loses)return -100;
    if(m.clear||m.finishes)return 100;
    if(m.gain)return total(m.gain)+(total(m.echo)||0)*0.01;
    const next=s.needs.some((row,i)=>row.includes(m.ladle)&&!s.filled[i].includes(m.ladle)&&!m.gains[i].includes(m.ladle));
    return m.count+Number(next)*0.4+(m.cost===0?0.95:0);
  };
  return s.actions.filter(id=>id!=="undo"&&weight(id)>-100).sort((a,b)=>weight(b)-weight(a));
}
function search(seed,prefix,limit=12000){
  let visited=0;
  const seen=new Set();
  function walk(path){
    if(++visited>limit||path.length>=99)return null;
    const s=after(seed,path);
    if(s.phase==="won")return path;
    if(s.phase==="lost")return null;
    // This is a bounded witness search. Its deduplication cannot certify impossibility.
    const key=JSON.stringify([s.stage,s.plays,s.deck,s.hand,s.filled,s.progress,s.ladle,s.prev,s.actions,s.offers]);
    if(seen.has(key))return null;
    seen.add(key);
    for(const id of order(s)){
      if(visited>=limit)break;
      const route=walk([...path,id]);
      if(route)return route;
    }
    return null;
  }
  const path=walk(prefix);
  return {seed,path,visited};
}

const count=Number(process.argv[2]||128);
const seeds=Array.from({length:count},(_,i)=>[733,0,1,2147483648,4294967295][i]??(Math.imul(i,2654435761)>>>0));
const witnesses=seeds.map(seed=>search(seed,[]));
const first=after(733,[]);
const options=first.actions.map(id=>{
  const board=after(733,[id]);
  return {action:id,summary:board.summary,after:hash(JSON.stringify(board)),
    actions:board.actions,solution:search(733,[id],2000)};
});
const report={sha256:hash(html),seed:733,opening:first.summary,options,
  seeds:witnesses.length,solved:witnesses.filter(w=>w.path).length,
  missing:witnesses.filter(w=>!w.path).map(w=>w.seed),witnesses};
fs.writeFileSync("/output/witnesses.json",JSON.stringify(report,null,2)+"\n");
console.log(report.solved,report.seeds,report.missing.slice(0,6),options.map(o=>[o.action,o.solution.path?.length||0]));
