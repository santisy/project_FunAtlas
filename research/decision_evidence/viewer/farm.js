// The observations and proposal states come from the scripted, local MCP exchange.
const trial={mode:0,field:1}
function cropIcon(){
  return `<svg viewBox="0 0 65 80" aria-hidden="true" class="crop" fill="none" stroke="#19213e" stroke-width="2.75" stroke-linecap="round" stroke-linejoin="round">
    <ellipse cx="32" cy="70" rx="23" ry="6" fill="#aa6746" stroke="none"/>
    <path d="M30 44C20 30 11 14 26 11c9-2 10 11 8 19C39 15 51 10 54 21c3 11-18 17-18 27" fill="#58d4bf"/>
    <path d="M32 41C25 27 2 24 8 36c3 7 16 7 24 9z" fill="#82e9ca"/>
    <path d="M33 38q-14-4-18 10-3 10 17 22 22-9 18-22-2-12-17-10Z" fill="#ff9b53"/>
    <path d="m16 48 12 2m21 3-8 1m-18 5 6 1M35 42l6 2" stroke="#8e4124" stroke-width="2.2"/>
  </svg>`
}
function farmTest(){
  const tape=data.linked
  const mode=trial.mode, index=[9,10,12][mode], response=tape[index].result
  const plan=tape[mode?10:9].arguments.change.submission
  const row=plan.examples.observations[trial.field]
  const before=row.given.standing.value, after=row.candidate.kept.value, count=row.candidate.plans.value
  const state=['Replace the field','Preserve standing crops','Question the trigger']
  const receipt=['Counterexample','Within sample','Hypothesis withheld']
  const heading=['A worker replaces the whole field.','A worker waits for the last crop.','Does this older report apply here?']
  const detail=[
    'The new preset offers just one plan. On a partly planted or full field, it also replaces standing crops.',
    'All three examples preserve standing crops and keep two plans available. Those plans might still lead to identical outcomes.',
    'One player described a trigger on an empty field. The client has challenged its relevance to this build. The measured checks remain readable. The dependent suggestion is withheld.'
  ]
  const good=[after===before,count>=2]
  const farmLabel=['Empty','Partly planted','Full'][trial.field]
  const question=tape[0].arguments.request.brief.question
  const withdrawn=mode===2
  root.innerHTML=head('Local MCP walkthrough · 20 recorded calls',esc(question),
    'In this fictional design, a worker must preserve every standing crop and leave at least two plans available. Try the two proposals, then challenge a source. All three field states are hypothetical.')+
   `<div class="row stages">${state.map((s,i)=>`<button data-stage="${i}" aria-pressed="${i===mode}"><small>${i+1}</small>${esc(s)}</button>`).join('')}</div>
   <div class="layout farm">
     <section class="sheet">
       <div class="topline"><span class="eyebrow">Terrace Garden · Before sowing</span><span class="tag">${before} of 4 plots occupied</span></div>
       <div class="terrace" role="img" aria-label="${farmLabel}. ${before} original crops. ${before-after} would be lost.">
         ${Array.from({length:4},(_,i)=>`<div class="plotbox">
           <span>${i<before?cropIcon():'<i></i>'}</span>
           <b class="${i<before&&i>=after?'erased':''}">${i<after?'Kept':i<before?'Lost':'Empty'}</b>
         </div>`).join('')}
       </div>
       <div class="row picks">${['Empty','Partial','Full'].map((s,i)=>`<button class="subtle" data-field="${i}" aria-pressed="${i===trial.field}">${s}</button>`).join('')}</div>
       <h3>What changes on this plot?</h3>
       <div class="constraint"><span>Original crops kept</span><b class="${good[0]?'ok':'fail'}">${after} / ${before} · ${good[0]?'Pass':'Breach'}</b></div>
       <div class="constraint"><span>Plans available</span><b class="${good[1]?'ok':'fail'}">${count} of 2 required · ${good[1]?'Pass':'Breach'}</b></div>
       <p class="caption">The picture marks the fate of existing crops. The sample does not record the number of new seeds planted.</p>
       ${raw(row,'Inspect the submitted state')}
     </section>
     <section class="sheet farm-side" aria-live="polite">
       <span class="eyebrow">All three states · ${receipt[mode]}</span>
       <h2>${esc(heading[mode])}</h2><p>${esc(detail[mode])}</p>
       ${response.maker_hypothesis?`<div class="note"><b>Maker hypothesis</b><p>${esc(response.maker_hypothesis.prediction)}</p>
         <h4>Reconsider it if</h4><p>${esc(response.maker_hypothesis.reverse_if)}</p></div>`:
         withdrawn?`<div class="note warning"><b>Objection recorded</b><p>${esc(response.holds[0].concern)}</p>
         <p>Client 1 sees ${tape[13].result.groups[0].accounts.length} accounts for that rule. Client 2 still sees ${tape[16].result.groups[0].accounts.length}. No public record has changed.</p></div>`:
         `<div class="note warning"><b>First crop loss</b><p>The partial field has one standing crop. None survive. Even the empty field fails the plan requirement.</p></div>`}
       <div class="row bottom"><button class="action" id="progress">${['Test the repair','Challenge the source','Replay the check'][mode]} ${arrow}</button></div>
       ${more('outcomes','Compare the two harvests','quiet')}
       ${raw(response,'Inspect the MCP response · '+(index+1))}
     </section>
   </div>
   <article class="sheet">
     <div class="topline"><h3>Where the question came from</h3><button class="quiet" id="farm-origin">All five accounts ${arrow}</button></div>
     <p>Rusty’s Retirement has a rule summary about delegating work. One account describes planning and another describes waiting to finish. A third reports a condition on sowing. Relevance to Terrace Garden remains a hypothesis.</p>
     <p class="caption">This walkthrough replays three points in a scripted client session. Switching steps moves through recorded states. It cannot edit a build, restore a challenged source in a live session or measure enjoyment.</p>
     <details class="raw"><summary>All 20 client exchanges · 4 deliberate rejections</summary>
       <p>Client 1 tests an unopened citation, a missing rule, a changed connection and a withdrawn connection. Client 2 verifies isolation. Rejections retain a boolean flag only.</p>
       ${tape.map(({client,tool,arguments:args,result},i)=>raw({arguments:args,result},`${i+1} · Client ${client} · ${tool}${result.error?' · Expected rejection':''}`)).join('')}
     </details>
   </article>`
  function go(key,idx){
    const before=$('.stages').getBoundingClientRect().top
    if(key==='field')trial.field=idx
    else trial.mode=idx
    farmTest()
    scrollBy(0,$('.stages').getBoundingClientRect().top-before)
    focusControl(`[data-${key}="${idx}"]`)
  }
  bind('field',v=>go('field',Number(v)))
  bind('stage',v=>go('stage',Number(v)))
  $('#progress').onclick=()=>{
    go('stage',(mode+1)%3)
    if($('.stages').getBoundingClientRect().top<0)$('.stages').scrollIntoView({block:'start'})
  }
  $('#farm-origin').onclick=()=>jumpCase(83)
}
