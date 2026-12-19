// Reconstruct each comparison from terminal browser receipts. No game or model code.
const flightCheck={mode:'5',prefix:'1211',probe:'distance'}
function showRisk(){Object.assign(flightCheck,{mode:'5',prefix:'1211',probe:'distance'})}
const lenses={
  distance:'Deliveries · Distance only',
  delivered:'Deliveries · Distance + fuel',
  delivered_cap:'Deliveries · Stop at 22 + fuel',
  fuel:'Deliveries · Fuel only',
  all:'All endings · Distance + fuel',
  all_cap:'All endings · Stop at 22 + fuel'
}
const verdicts={
  no_eligible:'Delivery is already out of reach.',
  one_eligible:'Only one move keeps a delivery possible.',
  same_outcomes:'The measured results match for qualifying moves.',
  same_frontier:'They share the best results, but other results differ.',
  partial_cover:'A move keeps every best result within reach.',
  split:'No one move keeps every best result available.'
}
function distinctOutcomes(nodes,p,probe){
  const method=data.consequences.probes[probe]
  const allRoutes=Object.keys(nodes).filter(k=>k.startsWith(p)&&nodes[k].result).sort()
  const unique=new Map()
  const observations=nodes[p].menu.map((button,i)=>{
    const paths=allRoutes.filter(k=>k[p.length]===String(i+1))
    const wins=paths.filter(k=>nodes[k].result==='delivered')
    const misses=paths.filter(k=>nodes[k].result!=='delivered')
    const measured=method.include==='all'?paths:wins
    const vectors=new Map()
    for(const k of measured){
      const v=method.objectives.map(m=>Math.min(nodes[k][m.field],m.target?.value??Infinity))
      const id=v.join(',')
      if(!unique.has(id))unique.set(id,{v,owners:new Set()})
      unique.get(id).owners.add(i)
      if(!vectors.has(id))vectors.set(id,k)
    }
    const desc=button.label.startsWith('Add ')?'Add ':''
    return {name:desc+named(button),wins,misses,vectors}
  })
  const frontier=[]
  for(const [id,{v}] of unique){
    if(![...unique.values()].some(r=>r.v!==v&&r.v.every((x,i)=>x>=v[i])))frontier.push(id)
  }
  for(const row of observations){
    row.best=frontier.filter(id=>row.vectors.has(id))
    row.exclusive=row.best.filter(id=>unique.get(id).owners.size===1)
  }
  const live=observations.filter(o=>o.vectors.size)
  const full=live.filter(o=>o.best.length===frontier.length)
  const identical=live.every(o=>o.vectors.size===unique.size)
  const status=!live.length?'no_eligible':live.length===1?'one_eligible':
    identical?'same_outcomes':full.length===live.length?'same_frontier':full.length?'partial_cover':'split'
  return {observations,status,frontier,full,live,unique:unique.size}
}
function flightBranch(row,nodes,probe){
  const {wins,misses,best,exclusive,vectors}=row
  const eligible=data.consequences.probes[probe].include
  const available=[...vectors.keys()].sort().map(id=>id.split(','))
  const note=probe==='distance'&&available.length&&available.length<=5?
    'Winning distances · '+available.flat().map(x=>x+' km').join(', '):
    available.length?`${count(available.length)} measured result${available.length>1?'s':''}`:'No qualifying result'
  const show=(k,caption)=>{
    const point=nodes[k]
    return `<button class="path-proof" data-ending="${k}">
      <span>${caption} · ${esc(k)} ${arrow}</span>
      <b>${point.distance} km · ${point.fuel} fuel</b></button>`
  }
  const first=exclusive[0]||best[0]||vectors.keys().next().value
  const example=vectors.get(first)
  const detail=exclusive.length?'Lost if removed':best.length?'Shared best result':'Sample ending'
  let witness=example?show(example,detail):''
  if(misses.length&&(!example||nodes[example].result==='delivered'))witness+=show(misses[0],'Miss')
  if(wins.length&&example&&nodes[example].result!=='delivered')witness+=show(wins[0],'Delivery')
  return `<article class="sheet option-view" data-results="${vectors.size}" data-losses="${exclusive.length}" data-best="${best.length}" data-qualified="${eligible==='goal'?wins.length:wins.length+misses.length}">
    <div class="topline"><h3>${esc(row.name)}</h3><span class="tag ${wins.length?'':'out'}">${wins.length?'Can deliver':'Cannot deliver'}</span></div>
    <div class="path-bars">
      <span style="width:${100*wins.length/(wins.length+misses.length)}%"></span>
    </div>
    <div class="path-key"><b>${count(wins.length)} delivered</b><b>${count(misses.length)} short</b></div>
    <p class="caption">${esc(note)}</p>
    <p class="caption">${eligible==='goal'&&!wins.length?'Excluded from comparison.':`${best.length} best result${best.length===1?'':'s'} · ${exclusive.length} exclusive`}</p>
    <div class="path-proofs">${witness}</div>
  </article>`
}
function compareFlights(){
  const {mode,prefix:p,probe}=flightCheck
  const summary=data.consequences.all
  const book=data.consequences
  const nodes=data.sky[mode],current=nodes[p]
  const chart=book.tables['creation-'+(Number(mode)-4)+'-733']
  const {observations,status,frontier,full,live,unique}=distinctOutcomes(nodes,p,probe)
  const reference=book.labels[chart.prefixes[p][book.columns.indexOf(probe)]]
  if(reference!==status)throw new Error('Unverified flight interpretation')
  const reached=observations.filter(o=>o.wins.length)
  const safe=reached.filter(o=>!o.misses.length)
  const successOnly=book.probes[probe].include==='goal'
  const proof=Object.values(data.outcomeProofs).find(r=>mode==='5'&&p===r.prefix&&
    JSON.stringify(r.result.request.objectives.map(m=>m.field))===JSON.stringify(book.probes[probe].objectives.map(m=>m.field))&&
    successOnly&&!probe.includes('cap'))
  const conclusion=successOnly&&safe.length&&safe.length<reached.length?
    `A missed delivery is still possible after ${reached.filter(r=>r.misses.length).map(r=>r.name).join(' or ')}. Every recorded ending after ${safe.map(r=>r.name).join(' or ')} succeeds.`:
    !successOnly&&reached.length<2&&status==='split'?'That apparent trade-off includes a failed delivery. Protect the delivery requirement first.':
    status==='one_eligible'?`Only ${live[0].name} keeps a way to deliver. The other options have no successful continuation.`:
    status==='no_eligible'?'Go back to an earlier flight. No remaining card can recover this delivery.':
    status==='split'?'Choosing a move rules out at least one best result. Check whether any extra distance or fuel is actually rewarded.':
    status==='partial_cover'?`${full.map(r=>r.name).join(' or ')} can reach every best result. Delivery risk and the steps needed can still differ.`:
      'Comparing this set leaves out differences in intermediate choices, timing and clarity.'
  const menus=Object.keys(chart.prefixes).sort((a,b)=>a.length-b.length||a.localeCompare(b))
  const trips=summary.probes.all.split_live
  const names=routeLabels(nodes,p)
  const description=names.length?names.map((s,i)=>(i===2?'Add ':'')+s).join(' → '):'Start'
  root.innerHTML=head('Sky Post · Recorded outcomes','Which move changes the ending?',
    'Deliver the mail by reaching 22 km. The bars count every recorded finish after a move. Select a numbered finish to see the route. Real players may take very different paths.')+
  `<div class="row sample-menus">
    <button class="subtle" data-load="risk">Same distances, one miss</button>
    <button class="subtle" data-load="split">Distance or fuel?</button>
    <button class="subtle" data-load="trap">One viable move</button>
    ${more('outcomes','Try the farm plans','quiet')}
  </div>
  <section class="sheet flight-config">
    <div class="choice-picks">
      <label>Opening<select id="choice-build">${['5','6'].map(v=>`<option value="${v}" ${v===mode?'selected':''}>${v} km · Weather 733</option>`).join('')}</select></label>
      <label>Buttons already pressed<select id="choice-prefix">${menus.map(k=>`<option value="${k}" ${k===p?'selected':''}>${k.split('').join(' · ')||'From the start'}</option>`).join('')}</select></label>
      <label>Compare possible finishes<select id="choice-value">${Object.entries(lenses).map(([key,s])=>`<option value="${key}" ${key===probe?'selected':''}>${s}</option>`).join('')}</select></label>
    </div>
    <div class="topline"><b>${esc(description)}</b><span>${current.distance} km · ${current.fuel} fuel · ${current.left} flight${current.left===1?'':'s'} left</span></div>
    <p class="caption">${successOnly?'Only deliveries qualify.':'This test also rewards routes that miss delivery.'} ${probe.includes('cap')?'Extra distance beyond 22 km is ignored.':'Higher values on the selected measures count as better.'} Only reaching 22 km is an established goal. Other rewards are hypothetical.</p>
  </section>
  <div class="path-grid ${observations.length===2?'pair':''}">${observations.map(o=>flightBranch(o,nodes,probe)).join('')}</div>
  <section class="sheet choice-explainer" id="flight-verdict" data-status="${status}" data-frontier="${frontier.length}" data-distinct="${unique}" aria-live="polite">
    <div class="topline"><h2>${verdicts[status]}</h2><span>${frontier.length} best result${frontier.length===1?'':'s'}</span></div>
    <p>${esc(conclusion)}</p>
    <p class="caption">A best result cannot improve on one selected measure without losing ground on another. An exclusive result becomes unreachable if that move alone is removed. The numbered links are exact button sequences, starting from the first flight.</p>
    <button class="quiet" data-ending="${p}">Play from this position ${arrow}</button>
    ${proof?raw(proof.result,'Inspect the recorded tool calculation'):''}
  </section>
  <article class="sheet">
    <span class="eyebrow">Why the objective matters · ${count(summary.decisions)} related decisions</span>
    <h2>A missed delivery can still look efficient.</h2>
    <p>At how many positions does no single move leave all the best outcomes available? Change what counts as a good ending and the picture changes.</p>
    <div class="bars">${[['All endings','all'],['Deliveries only','delivered'],['Stop at 22 km¹','delivered_cap']].map(([title,key])=>{
      const n=summary.probes[key].statuses.split||0
      return `<div class="barrow"><span>${title}</span><div><i class="grown" style="width:${100*n/summary.decisions}%"></i></div><b>${count(n)}</b></div>`
    }).join('')}</div>
    <p>Of the ${count(summary.probes.all.statuses.split)} apparent trade-offs when extra distance and fuel both count, ${count(trips['0'])} occur after delivery is already impossible. Another ${count(trips['1'])} leave only one move that can still deliver.</p>
    <p class="caption">¹ Only delivered endings, distance capped at 22. This leaves fuel as the sole variable, so a split is mathematically impossible. The summary uses eight related tables from one game, including six archived tables and the two browser runs above. No preference rating or likelihood of play.</p>
    ${raw(summary,'See the six objective checks')}
  </article>`
  function update(key,value){
    flightCheck[key]=value
    compareFlights()
    focusControl('#choice-'+({prefix:'prefix',mode:'build',probe:'value'})[key])
  }
  $('#choice-build').onchange=e=>update('mode',e.target.value)
  $('#choice-prefix').onchange=e=>update('prefix',e.target.value)
  $('#choice-value').onchange=e=>update('probe',e.target.value)
  bind('load',v=>{
    if(v==='risk')showRisk()
    else Object.assign(flightCheck,{mode:'5',prefix:v==='split'?'2':'1322',probe:'delivered'})
    compareFlights()
    focusControl('[data-load="'+v+'"]')
  })
  bind('ending',v=>{
    Object.assign(flight,{mode,prefix:v,show:true})
    location.hash='#flight'
  })
}
