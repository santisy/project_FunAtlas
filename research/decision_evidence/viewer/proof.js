// A worked example with a preserved win, a preserved loss and a changed optimum.
const proofView={priority:'latest',extra:false}
function showProof(){
  const state=proofView
  const {packets,controls,study}=data.proofs
  const original='33414',old='33124',repair='33412'
  const play=(r,path)=>controls.find(c=>c.header.mechanic===r).plays.find(p=>trialSlots(p.path)===path)
  const won=(r,path)=>play(r,path).end==='Two happy cats!'
  const button=(rule,path)=>{
    const win=won(rule,path)
    return `<button data-route="${rule}-${path}" class="${win?'hit':'miss'}" aria-label="Inspect ${trialNames[rule]} ${digits(path)}">
      ${win?'Win':'Loss'} <span aria-hidden="true">↗</span></button>`
  }
  root.innerHTML=`${head('Version check &nbsp; / &nbsp; Selected example','Can a winning fix go stale?',
    'Fill both orders in five moves. In Neighbors, the chosen card and its right neighbor feed the cats and swap places. In Spoon, the card and the spoon do this instead. Does the old advice still hold?')}
    <section class="sheet proof-game">
      <div class="topline"><span class="eyebrow">Midnight Noodle Club</span>
        ${pills(trialPriorities,state.priority,'cert-goal')}</div>
      <div id="proof-matrix"></div>
      <p class="caption">Select a win or loss to open that sequence in Loss report. Inputs are button positions. The rules and orders differ between versions.</p>
      <div class="proof-answer" aria-live="polite"></div>
      <button class="action" id="proof-toggle"></button>
    </section>
    <section id="proof-records"></section>
    <section class="sheet proof-summary"></section>
    <article class="band"><div><span class="eyebrow">Local checks</span>
      <h2>Keep the observation with the claim.</h2>
      <p>One earlier result can settle a new loss. A challenged run can withdraw a whole series. Review both cases through the saved MCP exchanges.</p>
      </div>${more('memory','Inspect replay history','action light')}</article>`
  function update(){
    const k=state.priority, latest=k==='latest', past=packets['neighbors-'+k], fresh=packets['spoon-'+k]
    const metric=study[k],selected=state.extra
    const matrix=[[original,'Original loss'],[old,'Earlier fix']]
    if(selected)matrix.push([repair,'One more test'])
    $('#proof-matrix').innerHTML=`<div class="proof-grid proof-labels"><span>Input sequence</span>
      <span>${dinerFace(true)}Neighbors</span><span>${dinerFace(false)}Spoon</span></div>
      ${matrix.map(([path,what])=>`<div class="proof-grid" data-case="${path}">
        <div><span>${what}</span>${replayTokens(path,original,'compared')}</div>
        ${button('neighbors',path)}${button('spoon',path)}</div>`).join('')}`
    const aim=latest?'How late can the first change come?':'How few positions can change?'
    const then=latest?'The first change had to come by move 3. All 16 ways to finish after 3–3–4 failed.':
      'Two edits were necessary. Each of the 15 ways to change just one button failed.'
    const now=latest?'The first change can wait until move 5. There is no later button.':
      'One change is enough. The starting loss already rules out zero changes.'
    $('.proof-answer').innerHTML=`<h2>${aim}</h2><div class="duo">
      <div><span class="eyebrow">Neighbors &nbsp; / &nbsp; ${past.records.length} recordings</span>
        <p>${then}</p></div>
      <div><span class="eyebrow">Spoon &nbsp; / &nbsp; ${selected?'New proof':'First two checks'}</span>
        <p>${selected?now:'The earlier fix still works. These two recordings leave the optimum open.'}</p></div>
    </div>`
    $('#proof-toggle').innerHTML=selected?'Back to the first two checks':`Try ending with button 2 ${arrow}`
    $('#proof-toggle').setAttribute('aria-expanded',String(selected))
    $('#proof-records').innerHTML=`<section class="sheet">
       <h2>What evidence is necessary?</h2>
       <p>Keep the loss, a winning alternative and any observations needed to exclude a better solution. A record includes the complete menu before each action, a result and an artifact digest.</p>
       <details class="raw"><summary>Inspect the ${past.records.length} required Neighbors outcomes</summary>
       <div class="proof-list">${past.records.map((r,i)=>{
         const path=trialSlots(r.path)
         return `<div><b>${digits(path)}</b><span>${i===0?'Loss':i===1?'Witness':'Excluded'}</span>${button('neighbors',path)}</div>`
       }).join('')}</div></details>
       ${raw(past,'Historical Neighbors proof')}
       ${selected?raw(fresh,'Historical Spoon proof'):''}
       <details class="raw"><summary>How was this example selected?</summary>
         <p>This was the first shared loss in button order that exposed both errors in this direction. The contrast was known before confirmation. We replayed 26 distinct routes per rule in offline Chromium. The 52 plays include the original loss, old fix, every one-button edit and all endings starting with 3–3–4. Overlapping routes count once per rule.</p>
         ${raw(controls,'All 52 recorded playthroughs')}
       </details>
    </section>`
    $('.proof-summary').innerHTML=`<span class="eyebrow">Earlier sequential study &nbsp; / &nbsp; Four directed switches</span>
      <h2>How often did the two checks miss a better solution?</h2>
      <div class="trio proof-counts">
        <div><b>${count(metric.proofs)}</b><p>Proved answers in the original scenarios</p></div>
        <div><b>${count(metric.stable_pair)}</b><p>Original still lost and its old fix still won</p></div>
        <div><b>${count(metric.retest.better_alternative)}</b><p>Of those, a better alternative now existed</p></div>
      </div>
      <p>With the ${latest?'latest-change':'fewest-edits'} question, the median pool held ${metric.known.median} records. The median proof needed ${metric.needed.median}. We checked each claim again after deleting each required recording in turn. Every deletion left the claim unproved.</p>
      <p class="caption">Both directions of each scenario pair are included. The count concerns previously proved questions on fixed tables. These are related routes, with no estimate of general update risk or player enjoyment. The verifier cannot detect a consistently missing option or authenticate the caller.</p>`
    bind('route',v=>{
      const [rule,path]=v.split('-')
      const turn=lastChance(data.losses.games[rule],path)?.step||5
      Object.assign(noodle,{mode:rule,path,at:turn})
      location.hash='timing'
    })
    all('[data-cert-goal]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.certGoal===k)))
  }
  bind('cert-goal',k=>{state.priority=k;update()})
  $('#proof-toggle').onclick=()=>{state.extra=!state.extra;update()}
  update()
}
