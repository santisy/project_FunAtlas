// Expose only the facts the user has selected. Paths identify question rows, never features.
const study = data.clarify
const fieldNames = {distance:'Distance', fuel:'Fuel', left:'Flights left', previous:'Last action'}
const everyField = Object.keys(fieldNames)
const inquiry = {chart:study.sample.chart, path:'11122', fields:new Set(everyField.slice(0,3)), answer:'unknown'}
const pretty = name=>name.split('-').map(label).join(' ')
const cardSet = r=>Object.keys(r.choices).sort().join(' ')
const live = (r,name)=>r.choices[name][0]>=22
const anyLive = r=>Object.keys(r.choices).some(k=>live(r,k))
function questionTree(rows,fields) {
  const shared=Object.keys(rows[0].choices).sort().filter(name=>rows.every(r=>live(r,name)))
  const closed=rows.filter(r=>!anyLive(r)).length
  const status=shared.length?'preserve':closed===rows.length?'closed':closed?'mixed':'incompatible'
  const done=!!shared.length||closed===rows.length
  let best={status,shared,closed,covered:done?rows.length:0,cost:0,worst:0,ask:''}
  if(done)return best
  for(const key of [...fields].sort()){
    const groups=new Map()
    for (const r of rows) {
      const value=r.state[key]
      if(!groups.has(value))groups.set(value,[])
      groups.get(value).push(r)
    }
    if(groups.size===1)continue
    let covered=0,cost=rows.length,worst=0
    for(const group of groups.values()){
      const child=questionTree(group,fields.filter(k=>k!==key))
      covered+=child.covered
      cost+=child.cost
      worst=Math.max(worst,child.worst+1)
    }
    if(covered>best.covered || (covered===best.covered&&(cost<best.cost||cost===best.cost&&worst<best.worst)))
      best={status,shared,closed,covered,cost,worst,ask:key}
  }
  return best
}
function matching(chart,row,fields){
  return Object.entries(chart).filter(([,r])=>cardSet(r)===cardSet(row)&&fields.every(k=>r.state[k]===row.state[k]))
}
function ranges(matches){
  return Object.keys(matches[0][1].choices).map(k=>{
    const endings=matches.map(([,r])=>r.choices[k][0]), lo=Math.min(...endings),hi=Math.max(...endings)
    const text=lo===hi?lo:lo+'–'+hi
    const status=lo>=22?'All can finish':hi>=22?'Depends':'Falls short'
    return `<div class="landing ${lo>=22?'can':hi>=22?'maybe':''}"><span>${esc(pretty(k))}</span>
    <b>${text} km</b><small>${status}</small></div>`
  }).join('')
}
function example(){
  const pick=inquiry.answer
  const chart=study.charts[study.sample.chart]
  const path=pick==='tailwind'?'12133':'11122'
  const subset=matching(chart,chart[path],everyField.slice(0,pick==='unknown'?3:4))
  const result=study.sample.calls[{unknown:3,sprint:4,tailwind:5}[pick]]
  const [title,reason]={
    unknown:['Can we reach 22 km?','Three paths still have a way to win. Three have none. Ask one more question before naming a card.'],
    sprint:['Every option falls short.','Sprint gets closest at 21 km. The 22 km goal is already out of reach for all three matching paths.'],
    tailwind:['Play Glide to reach 22 km.','Glide adds the 6 km you need on all three matching paths. The other two cards fall short.']
  }[pick]
  $('#worked-result').innerHTML=`<span class="eyebrow">${subset.length} matching histories &nbsp; / &nbsp; ${esc(result.result.status)}</span>
    <h2>${title}</h2><p>${reason}</p>
    <div class="landings">${ranges(subset)}</div>
    <p class="caption">Final distance after the last flight. A range means the same card can land at different distances.</p>
    ${raw(result,'Read the recorded MCP question and reply')}`
}
function projectName(key){
  const [p,b,s]=key.split('-')
  return (p==='revision'?'Revision':'Original')+' '+b+' · Weather '+s
}
function histories(choices){
  return choices.map(([key,row])=>`<li><b>${key||'Start'}</b><span>${esc(row.path.map(pretty).join(' → ')||'Before takeoff')}</span>
   <span>${esc(Object.keys(row.choices).filter(k=>live(row,k)).map(pretty).join(', ')||'No route')}</span></li>`).join('')
}
function explore(){
  const {chart,path,fields}=inquiry
  const set=study.charts[chart], row=set[path]
  const shown=everyField.filter(k=>fields.has(k)), hidden=everyField.filter(k=>!fields.has(k))
  const group=matching(set,row,shown), computed=questionTree(group.map(([,r])=>r),hidden)
  const {shared,ask,worst,covered,status,closed}=computed
  const summary=study.counts[shown.join('+')||'menu']
  const verdict=ask?'Ask about '+fieldNames[ask].toLowerCase():
    status==='preserve'?shared.map(pretty).join(' or '):status==='closed'?'No winning route':'Hold the answer'
  const why={
    preserve:'Each listed move keeps a winning route open for every matching history. Later choices still matter.',
    closed:'Every recorded continuation misses the target for all of the matching histories.',
    mixed:`${closed} of ${group.length} matching histories have no route left. Others can still win.`,
    incompatible:'Each history has a route to victory. No single move works across all of them.'
  }[status]
  const fieldsHTML=everyField.map(k=>{
    let v=row.state[k]
    if(k==='previous')v=pretty(v)
    if(k==='distance')v+=' km'
    const active=fields.has(k)
    return `<button data-known="${k}" aria-pressed="${active}"><span>${fieldNames[k]}</span><b>${active?esc(v):'Hidden'}</b></button>`
  }).join('')
  $('#field-selection').innerHTML=fieldsHTML
  $('#disclosure').innerHTML=`<p class="menu-keys"><b>Choices</b> ${esc(Object.keys(row.choices).map(pretty).join(' · '))}</p>
    <div class="note ${!shared.length?'open':''}" data-result="${status}" data-next="${ask}">
    <span class="micro">${group.length} match${group.length===1?'':'es'} · ${ask?'Ask':status==='preserve'?'Preserve':status==='closed'?'Closed':'Unresolved'}</span>
    <h3>${esc(verdict)}</h3><p>${why} ${ask?`At most ${worst} further question${worst===1?'':'s'} can settle ${covered} of these ${group.length} cases.`:''}</p>
    ${ask?`<button class="action" id="next-field">Reveal ${fieldNames[ask].toLowerCase()} ${arrow}</button>`:''}</div>
    <details class="raw"><summary>See matches and moves that preserve a win</summary>
      <p class="caption">Paths are shown as evidence. They never supply a hidden answer.</p>
      <ol class="match-list">${histories(group)}</ol></details>`
  $('#overall').innerHTML=`<span class="micro">All eight tables · Same fields</span>
    <div class="total-count"><b>${count(summary.resolved)}</b> / 1,976</div><h3>positions can be settled</h3>
    <div class="parts" role="img" aria-label="Resolved and unresolved positions">
    ${[summary.preserve,summary.closed,1976-summary.resolved].map(n=>`<i style="width:${100*n/1976}%"></i>`).join('')}</div>
    ${[['A common move',summary.preserve],['No winning route',summary.closed],['Still unresolved',1976-summary.resolved]].map(([k,n])=>item(k,count(n))).join('')}
    <p class="caption">Each table is checked separately. A position is a distinct sequence of inputs before a choice. Many share history. These are in-table deductions, with each position included in its own reference set.</p>
    <p class="caption">When fields come from the whole history they can identify a single row. Even the four fields here produce 1,012 singleton rows. These results cannot predict performance on unseen games.</p>`
  bind('known',k=>{
    if(fields.has(k))fields.delete(k);else fields.add(k)
    explore()
    focusControl('[data-known="'+k+'"]')
  })
  if(ask)$('#next-field').onclick=()=>{fields.add(ask);explore();focusControl('[data-known="'+ask+'"]')}
}
function updatePaths(){
  const keys=Object.keys(study.charts[inquiry.chart]).sort((a,b)=>a.length-b.length||a.localeCompare(b))
  $('#path-list').innerHTML=keys.map((k,i)=>`<option value="${k}">${String(i+1).padStart(3,'0')} · ${k?'Buttons '+k:'Start'}</option>`).join('')
  $('#path-list').value=inquiry.path
  explore()
}
function clarify(){
  const model=study.cost, transfer=study.transfers['revision-three-all']
  root.innerHTML=`<div class="sectionline"><span class="eyebrow">Sky Post &nbsp; / &nbsp; Archived revision 1 · Weather 733</span>${more('flight','Back to flight replay','quiet')}</div>
    ${head('Decision review','What did you play last?','One flight remains. The same counters and cards can lead to different answers. Try both replies below to see when an agent can recommend a move.')}
    <div class="duo qa-demo">
    <section class="postcard">
      <div class="stamp"><span class="micro">16 / 22 km &nbsp; · &nbsp; 4 fuel</span><span class="tag">1 flight left</span></div>
      ${skyIllustration(16)}
      <div class="mailer"><p>Available now &nbsp; <b>Glide · Sprint · Tailwind</b></p>
      <h3>Which card did you play on the last flight?</h3>
      ${pills({sprint:'Sprint',tailwind:'Tailwind',unknown:'I don’t know'},inquiry.answer,'reply')}
      </div>
    </section>
    <article class="sheet" id="worked-result" aria-live="polite"></article>
    </div>
    <p class="caption">This example replays three calls from an isolated client. It shows an association within the submitted table. It cannot establish which rule made Glide change. The archived revision differs from the two original browser runs.</p>
    <div class="sectionlabel"><span>Explore every position</span><span>4 versions &nbsp; · &nbsp; 2 weather settings each</span></div>
    <div class="layout">
      <section class="sheet observables">
        <h2>Which facts are enough?</h2><p>Pick a position, then hide or reveal facts. Only the card names and revealed values enter the decision. Every move name must keep the same meaning within a table.</p>
        <div class="qa-select"><label>Table<select id="chart-list">${Object.keys(study.charts).map(k=>`<option value="${k}">${projectName(k)}</option>`).join('')}</select></label>
        <label>Position<select id="path-list"></select></label></div>
        <div class="field-grid" id="field-selection"></div>
        <div class="row"><button class="quiet" id="menu-only">Hide all facts</button><button class="quiet" id="all-facts">Reveal all four</button>
        <button class="quiet" id="show-gap">Load an unresolved pair</button></div>
        <div id="disclosure" aria-live="polite"></div>
      </section>
      <aside class="sheet" id="overall"></aside>
    </div>
    <article class="sheet">
      <h3>Where the shortcut fails</h3>
      <p>The original study used distance, fuel and flights left. Choosing the next question from the current matches used ${count(model.policy)} questions overall, against ${count(model.fixed)} with the best fixed order selected for each table. Both settled the same 1,857 positions.</p>
      <p>We examined the last action after seeing the first results. It separated 117 of the 119 ambiguous positions. Two still need more information. Carrying answers based on the three counters between the two revisions gave ${transfer.errors} wrong answers among ${transfer.covered} covered positions out of 988. Require a fresh observation after changing the build.</p>
      ${raw(study.transfers,'Inspect all transfer checks · 988 positions in each comparison')}
    </article>`
  bind('reply',(v,node)=>{
    inquiry.answer=v
    all('[data-reply]').forEach(e=>e.setAttribute('aria-pressed',String(node===e)))
    inquiry.chart=study.sample.chart
    inquiry.path=v==='tailwind'?'12133':'11122'
    inquiry.fields=new Set(everyField.slice(0,v==='unknown'?3:4))
    $('#chart-list').value=inquiry.chart
    updatePaths()
    example()
  })
  example()
  $('#chart-list').value=inquiry.chart
  $('#chart-list').onchange=e=>{inquiry.chart=e.target.value;updatePaths()}
  $('#path-list').onchange=e=>{inquiry.path=e.target.value;explore()}
  $('#menu-only').onclick=()=>{inquiry.fields.clear();explore()}
  $('#all-facts').onclick=()=>{inquiry.fields=new Set(everyField);explore()}
  $('#show-gap').onclick=()=>{
    inquiry.chart='revision-2-1991'
    inquiry.path='13233'
    inquiry.fields=new Set(everyField)
    $('#chart-list').value=inquiry.chart
    updatePaths()
    $('#disclosure details').open=true
  }
  updatePaths()
}
