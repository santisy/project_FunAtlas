// These supplementary readings never enter the measured search or the maker prompts.
const originState={title:'',status:'all',cell:'9-A4',position:72}
const sourcePairs=new Map(data.connections.links.map(r=>[r.receipt,r]))
const disposition={source_hold:'Held for review',near:'Adjacent detail',separate:'Separate change'}
const classes={N:'No match',R:'Adjacent',S:'Same operation'}
const ranked=['source_hold','near','separate']
const sortedTriads=[...data.triads.rows].sort((a,b)=>
  ranked.indexOf(a.status)-ranked.indexOf(b.status) ||
  data.announcements[a.update].game.localeCompare(data.announcements[b.update].game))
function declarations(){
  const {title,status,cell}=originState
  const choices=sortedTriads.filter(r=>(!title||String(data.announcements[r.update].app)===title)&&
    (status==='all'||r.status===status))
  const focus=choices.find(c=>c.cell===cell)||choices[0]
  const select=$('#combination')
  select.innerHTML=choices.map(t=>`<option value="${esc(t.cell)}">${esc(data.announcements[t.update].game)} · ${esc(sourcePairs.get(t.link).operation)} · ${esc(t.cell)}</option>`).join('')
  select.disabled=!choices.length
  $('#opportunity-count').textContent=count(choices.length)+' of '+count(data.triads.rows.length)
  const panel=$('#three-docs')
  if(!focus){
    select.innerHTML='<option>No combination</option>'
    panel.innerHTML='<section class="sheet"><h3>No combination meets both filters.</h3><p>Only 23 of the 62 games in this casebook have an eligible developer record.</p><button class="subtle bottom" id="reset-triples">Clear both filters</button></section>'
    $('#reset-triples').onclick=()=>{Object.assign(originState,{title:'',status:'all',cell:'9-A4'});sourceChecks()}
    return
  }
  select.value=originState.cell=focus.cell
  const pair=sourcePairs.get(focus.link)
  const update=data.announcements[focus.update]
  const bodies=[records[pair.rule],records[pair.player],update].sort((a,b)=>a.date.localeCompare(b.date))
  const isHeld=focus.status==='source_hold'
  const reason=focus.reason||'The joint reading found no clear match between this update and the action in the two other sources.'
  panel.innerHTML=`<div class="topline"><h2>${esc(update.game)}</h2><span class="tag">${disposition[focus.status]}</span></div>
    <p>Reviewed operation &nbsp; <b>${esc(pair.operation)}</b></p>
    <div class="trio">
    ${bodies.map(x=>`<section class="sheet document-${x.role}" data-role="${x.role}"><span class="micro">${esc(roles[x.role])}</span><h3>${esc(x.date)}</h3>
      <p>${esc(x.statement)}</p><details class="raw"><summary>Source and limits</summary>
      <p class="caption">${esc(x.limitation)}</p>${provenance(x)}</details></section>`).join('')}
    </div>
    <aside class="note ${isHeld?'warning':'open'}"><b>${isHeld?'The update came more than nine years after the player account.':'Why the sources stay separate'}</b>
      <p>${esc(reason)} ${isHeld?'The archive matched the digests, but the adjacent text still failed the full screen. A response to controller support cannot be inferred.':''}</p>
      <button class="quiet" id="back-pair">Open the rule and player evidence ${arrow}</button>
    </aside>
    <details class="raw"><summary>Review stages and word overlap</summary>
    <p>Three readings by one Codex reviewer. Repeated judgments may influence each other. The word test compares the reviewed operation with the update.</p>
    <p>Rule × update &nbsp; <b>${classes[focus.code[0]]}</b><br>Player × update &nbsp; <b>${classes[focus.code[1]]}</b><br>All three &nbsp; <b>${classes[focus.code[2]]}</b></p>
    <p>Shared terms &nbsp; ${esc(focus.shared.join(', ')||'None')}</p>${raw(focus,'Decision and source keys')}</details>`
  $('#back-pair').onclick=()=>jumpCase(pair.slot)
}
function extraReading(){
  const position=originState.position
  const rows=data.extraSources.records
  const {source,addition,group,receipt}=rows.find(t=>t.position===position)
  $('#extras-list').innerHTML=rows.map(t=>`<button data-origin="${t.position}" aria-pressed="${position===t.position}"><b>${esc(t.source.game)}</b>
    <span>${t.group==='recovered'?'Newly readable':'Already readable'} · ${esc(kinds[t.addition.kind])}</span></button>`).join('')
  $('#extra').innerHTML=`<div class="topline"><span class="eyebrow">${group==='recovered'?'Newly readable':'Already readable'}</span>
    <span class="code">${esc(source.date)}</span></div>
    <h2>${esc(source.game)}</h2><span class="tag">${esc(addition.scope)}</span>
    <h4>Released statement</h4><p class="body">${esc(source.statement)}</p>
    <div class="note"><b>What the context adds</b><p>${esc(addition.detail)}</p></div>
    <h4>How far it applies</h4><p>${esc(addition.limit)}</p>
    <p class="caption">Supporting region &nbsp; ${({before:'before the excerpt',after:'after the excerpt',span:'in the excerpt'})[addition.witness.zone]} · bytes ${count(addition.witness.start)}–${count(addition.witness.end)}. Separate exploratory reading.</p>
    ${provenance(source)}${raw({addition,receipt},'Scope check and annotation receipt')}`
  bind('origin',v=>{
    const y=$('#extras-list').scrollTop
    originState.position=Number(v)
    extraReading()
    $('#extras-list').scrollTop=y
    focusControl('[data-origin="'+v+'"]')
    if(innerWidth<802)$('#extra').scrollIntoView({block:'nearest'})
  })
}
function sourceChecks(){
  const titles=[...new Map(Object.values(data.announcements).map(c=>[c.app,c.game]))].sort((a,b)=>a[1].localeCompare(b[1]))
  const counts=data.formatting.context.policies
  root.innerHTML=head('Source review &nbsp; / &nbsp; Follow-up','Can these sources be joined?',
    'A rule, a player account and an announcement can describe one title and still refer to different actions. Of 331 combinations, just one shared an operation in all three readings. Even that one stayed out of the casebook as a triple.')+
    `<div class="row"><button class="action" id="held-example">Show the nine-year gap</button>
    <button class="quiet" id="jump-extra">See missing context ↓</button>${more('sources','Back to updates','quiet')}${more('reviews','Trace a player review','quiet')}</div>
    <div class="qa-select triad-filter">
      <label>Title<select id="triad-title"><option value="">All 23 titles</option>${titles.map(([k,v])=>`<option value="${k}">${esc(v)}</option>`).join('')}</select></label>
      <label>Reading<select id="triad-status"><option value="all">All dispositions</option>${ranked.map(k=>`<option value="${k}">${disposition[k]} · ${data.triads.outcomes[k]}</option>`).join('')}</select></label>
      <label>Combination &nbsp; <span id="opportunity-count"></span><select id="combination"></select></label>
    </div>
    <article id="three-docs" aria-live="polite"></article>
    <div class="sectionlabel" id="read-extra" tabindex="-1"><span>Ten context checks</span><span>Separate from the 24 automated additions kept after review</span></div>
    <div class="duo">
    <article class="sheet"><h2>A missing paragraph tag</h2>
      <p>We kept the same archived text and changed how formatting was recognized. Treating bare <code>[p]</code> tags as whitespace let 132 more complete windows pass the screen.</p>
      <div class="bars">${[['Literal text',counts.literal],['Existing parser',counts.study],['With paragraphs',counts.cautious]].map(([name,row],i)=>`<div class="barrow"><span>${name}</span><div><i class="${i===2?'grown':''}" style="width:${100*row.count/2345}%"></i></div><b>${count(row.count)}</b></div>`).join('')}</div>
      <p class="caption">Of 2,345 matched developer statements. Full windows include the cited span and up to 280 characters on each side. Each record already exists in the library.</p>
    </article>
    <article class="sheet"><h2>What survived review?</h2>
    <p>One AI reader saw 78 positions from different games with the group labels hidden. A potential new motive or boundary appeared in <b>10 of 38</b> newly readable windows and <b>7 of 40</b> retained windows.</p>
    <p>Seven of these 17 needed more context or had blocked fragments. The ten illustrations below keep the support and the limit together.</p>
    <p class="caption">A possible signature triggered extra screening during the reading. Seven of 78 positions stayed in the count as unknown. They are separate from the seven held after the first reading.</p>
    </article>
    </div>
    <div class="layout refs">
      <section class="sheet"><div class="eyebrow">Additional readings</div><div class="menu" id="extras-list"></div></section>
      <article class="sheet" id="extra" aria-live="polite"></article>
    </div>`
  $('#triad-title').value=originState.title
  $('#triad-status').value=originState.status
  $('#triad-title').onchange=e=>{originState.title=e.target.value;declarations()}
  $('#triad-status').onchange=e=>{originState.status=e.target.value;declarations()}
  $('#combination').onchange=e=>{originState.cell=e.target.value;declarations()}
  $('#held-example').onclick=()=>{
    $('#triad-title').value=originState.title=''
    $('#triad-status').value=originState.status='source_hold'
    declarations()
  }
  $('#jump-extra').onclick=()=>$('#read-extra').focus()
  declarations()
  extraReading()
}
