const sources={query:'',kind:'all',key:data.mcp[6].result.source.key}
const kinds={motive:'Design intent',boundary:'Condition',prior:'Previous rule'}
function showSource(){
  const list=data.records.filter(r=>(sources.kind==='all'||r.supplement===sources.kind)&&
    [r.game,r.context.scope,r.context.detail,r.statement,r.context.limit].join(' ').toLowerCase().includes(sources.query.toLowerCase().trim()))
  const selected=list.find(r=>r.source.key===sources.key)||list[0]
  const menu=$('#source-menu'), detail=$('#source-detail')
  $('#source-count').textContent=list.length+' of '+data.records.length+' records'
  if(!selected){
    menu.innerHTML='<p>No records match these filters.</p>'
    detail.innerHTML='<h2>Try a broader search</h2><p>The filter only covers 24 reviewed developer notes in this file.</p><button class="subtle" id="clear">Clear filters</button>'
    $('#clear').onclick=()=>{sources.kind='all';sources.query='';library()}
    return
  }
  sources.key=selected.source.key
  menu.innerHTML=list.map(r=>`<button data-src="${esc(r.source.key)}" aria-pressed="${r===selected}"><b>${esc(r.game)}</b><span>${esc(kinds[r.supplement])} · ${esc(r.date)}</span></button>`).join('')
  bind('src',key=>{
    sources.key=key;const pos=menu.scrollTop;showSource()
    menu.scrollTop=pos
    focusControl('#source-menu [aria-pressed=true]')
    if(innerWidth<820)detail.scrollIntoView({block:'nearest'})
  })
  const c=selected.context
  const position=({before:'Before the excerpt',span:'Inside the excerpt',after:'After the excerpt'})[c.witness.zone]
  detail.innerHTML=`<div class="topline"><span class="eyebrow">${esc(kinds[c.kind])}</span><span class="code">${esc(selected.date)}</span></div>
    <h2>${esc(selected.game)}</h2><span class="tag">${esc(selected.scope)}</span>
    <h4>Published change</h4><p class="body">${esc(selected.statement)}</p>
    <div class="note"><b>What the original summary left out</b><p>${esc(c.detail)}</p></div>
    <h4>Limit on transfer</h4><p>${esc(c.limit)}</p>
    <p class="caption">${esc(position)} · Bytes ${count(c.witness.start)}–${count(c.witness.end)} in the archived UTF-8 document. ${c.branch?'A distant branch notice qualifies this change. ':''}The addition has an AI reading and remains separate from the released note.</p>
    ${provenance(selected)}`
}
function library(){
  root.innerHTML=head('03 / Source review','What the summary left out',
    'Of 43 additions that passed the automated check, a later reading kept 24, held 8 and rejected 11. Search the 24 retained facts in this offline file. An announced goal does not establish an outcome.')+
    `<div class="row">${more('provenance','Check three sources and inspect lost context','quiet')}</div>
    <div class="filters"><label class="search">Search <input id="query" type="search" value="${esc(sources.query)}" placeholder="Game, mechanic or condition"></label>
      ${pills({all:'All',motive:'Intent · 17',boundary:'Conditions · 4',prior:'Prior rules · 3'},sources.kind,'kind')}</div>
    <div class="layout refs">
     <aside class="sheet"><div class="eyebrow" id="source-count" aria-live="polite"></div><div id="source-menu" class="menu"></div></aside>
     <article class="sheet" id="source-detail" aria-live="polite"></article>
    </div>
    <article class="sheet"><h3>What the reader can verify</h3><p>The library contains ${count(data.census.records)} searchable records. The experiment excludes 717 store listings. The stored document digest and exact byte range resolved for 19,396 of the other 19,397 statements. The local profile also screens potential personal credits and exposes ${count(data.lab.opened)} records. These checks establish where a passage came from. They cannot settle its interpretation.</p></article>`
  $('#query').oninput=e=>{sources.query=e.target.value;showSource()}
  bind('kind',key=>{sources.kind=key;library();focusControl('[data-kind="'+key+'"]')})
  showSource()
}

const steps=[
 ['Pin the brief','The maker requires at least one active terminal during service.'],
 ['Refuse a stale edit','A second write without the current revision cannot replace this brief.'],
 ['Reject an extra field','An unexpected argument is rejected before reaching the operation.'],
 ['Find a comparable change','The query narrows the search to a documented change to order terminals.'],
 ['Require a source check','The maker tried to cite an unopened reference.'],
 ['Reject a changed receipt','The given digest is different from the current source.'],
 ['Read the qualification','The update permits switching a terminal off. A separate condition requires a placed, active terminal before guests can order.'],
 ['Find a counterexample','During the handover the proposed state has zero terminals enabled. One is required.'],
 ['Test the repair','The same check now sees one active terminal. This passes for the submitted handover only.'],
 ['Reject a stale replacement','The maker tried to replace a checked proposal without its latest receipt.'],
 ['Keep an independent check','A second local proposal has no citation. It can be checked separately.'],
 ['Challenge the analogy','The maker objects that another build may have different modes. The challenge changes no public evidence.'],
 ['Block the withdrawn citation','The excluded record is no longer available in this session.'],
 ['Withhold dependent advice','The conditional suggestion is hidden. The local count is still available because it does not depend on the analogy.'],
 ['Keep the other result','The independent check is still visible and within its sample.'],
 ['Change the build','The new project revision invalidates both old reports.'],
 ['Refuse the previous revision','An older submission cannot establish compatibility in the new build.'],
 ['Start a separate client','A new process opens with no brief, challenges or stored checks.'],
 ['Check isolation','The second client cannot read the first client’s proposal.'],
 ['Resolve the same source','The separate client sees the unmodified public record.'],
 ['Return to the first client','The original session retains its own challenges and build revision.']
]
let step=7, showErrors=false
function logs(){
  const calls=data.mcp
  const call=calls[step]
  const args=call.arguments, out=call.result
  const session=step>=17&&step<=19?'Client 2':'Client 1'
  const fail=!!out.error
  const observation=out.checks?.rules?.[0]?.example
  const text=args.request?.brief?.question||args.request?.question||args.challenge?.objection||args.submission?.idea?.change||args.name
  const status=fail?'Expected rejection':out.status?label(out.status):'Completed'
  root.innerHTML=head('04 / Agent interface','How an objection changes advice',
    'A scripted client used the actual local MCP server with a fictional coffee stall. These are protocol checks, separate from the recommendation study. Expand the recorded payloads to inspect both sides.')+
    `<div class="row"><button class="subtle" data-log="7">Counterexample</button><button class="subtle" data-log="8">Repair</button>
     <button class="subtle" data-log="11">Objection</button><button class="subtle" data-log="13">Withheld result</button>
     <button class="subtle" data-log="17">Other client</button></div>
     <div class="layout refs">
     <aside class="sheet"><label class="check"><input type="checkbox" id="errors" ${showErrors?'checked':''}> Include 8 expected rejections</label>
       <div class="menu" id="step-menu">${calls.map((c,i)=>!showErrors&&c.result.error?'':`<button data-log="${i}" aria-pressed="${i===step}"><b>${String(i+1).padStart(2,'0')} &nbsp; ${steps[i][0]}</b><span>${c.result.error?'Rejected · ':''}${esc(c.tool)}</span></button>`).join('')}</div>
     </aside>
     <section class="sheet">
       <div class="topline"><span class="eyebrow">${session} &nbsp; / &nbsp; Exchange ${step+1} of ${calls.length}</span><span class="tag">${status}</span></div>
       <h2>${steps[step][0]}</h2><p class="body">${steps[step][1]}</p>
       ${text?`<h4>Client input</h4><p>${esc(text)}</p>`:''}
       ${observation?`<div class="readings">${item('Was',observation.baseline.value)}${item('Minimum',observation.expected.value)}${item('Observed',observation.observed.value)}</div>`:''}
       ${out.statement?`<div class="note"><b>${esc(out.game)}</b><p>${esc(out.statement)}</p><p>${esc(out.context.detail)}</p></div>`:''}
       ${out.holds?.length?`<div class="note warning"><b>Objection on file</b><p>${esc(out.holds[0].concern)}</p></div>`:''}
       ${out.maker_hypothesis?`<div class="note"><b>Maker hypothesis</b><p>${esc(out.maker_hypothesis.prediction)}</p></div>`:''}
       ${raw(args,'Request · '+call.tool)}${raw(out,fail?'Recorded rejection flag':'Structured response')}
       <div class="row bottom">${more('sources','Read the source','quiet')}<span class="caption">Hybrid local profile · No paid tools</span></div>
     </section></div>
     <p class="caption">The first client ran 18 calls, the second ran three. Inputs and structured results are retained for successful calls. Intentional errors retain the request and a boolean rejection flag. Nothing in this example changes the public release or transfers a belief between sessions.</p>`
  $('#errors').onchange=e=>{showErrors=e.target.checked;if(!showErrors&&out.error)step=7;logs();focusControl('#errors')}
  bind('log',v=>{step=Number(v);logs();focusControl('#step-menu [aria-pressed=true]')})
  const box=$('#step-menu'), active=$('[aria-pressed=true]',box)
  box.scrollTop=active.offsetTop-box.offsetTop-box.clientHeight*.32
}
