// The page reads saved replies. No observations are submitted to a live service.
const seriesView={game:'spoon',question:2,stop:false,priority:'fewest',table:'all',slice:'unseen',seed:'1702'}
function showSeries(){
  const state=seriesView, series=data.series
  root.innerHTML=`${head('Replay history &nbsp; / &nbsp; One fixed reset','Can a past win answer a new question?',
    'A maker shares a failed run and asks for the fewest button changes needed to win. Both clients get the same starting runs. One forgets earlier plays. One keeps the menus and endings it has already seen.')}
    <section class="sheet series-demo">
      <div class="topline"><span class="eyebrow">Selected browser examples</span>
        ${pills({spoon:'Spoon',neighbors:'Neighbors'},state.game,'series-rule')}</div>
      <div id="series-picker"></div>
      <div id="series-story" aria-live="polite"></div>
    </section>
    <div class="duo results series-arms" id="series-results" aria-live="polite"></div>
    <section id="series-evidence" class="sheet"></section>
    <section class="sheet series-withdraw">
      <div class="topline"><h2>What if the reset is disputed?</h2>
        <button class="subtle" id="series-toggle"></button></div>
      <div id="series-dispute" aria-live="polite"></div>
      <details class="raw"><summary>How were these examples chosen?</summary>
        <p>We inspected the complete tables first. In both puzzles the second question is a selected loss that the earlier plays help settle. The third is only one button away from an earlier win. The second client had already tried the third loss in Neighbors. The third loss in Spoon was new.</p>
        <p>The four sessions used 126 actual playthroughs in offline Chromium. They used scripted number keys and never voted. A separate server saw only submitted observations. Reads and withdrawals used the same MCP connection. This page shows saved records. It cannot change an actual project.</p>
      </details>
    </section>
    <section class="sheet replay-study series-study">
      <span class="eyebrow">All recorded routes &nbsp; / &nbsp; Separate policy comparison</span>
      <h2>Does it still help on new inputs?</h2>
      <p>Start with an empty history every 32 incoming runs. Let each method attempt up to 16 more rounds per loss. The chart counts how often each can prove the answer to the chosen question.</p>
      <div class="choice-picks">${[
        ['priority','Question',trialPriorities],['table','Game',trialNames],
        ['slice','Incoming losses',{unseen:'New to both',all:'All losses'}],
        ['seed','Order',{1702:'1702 · Primary',1703:'1703',1704:'1704'}]
      ].map(([k,title,opts])=>`<label>${title}<select id="series-${k}">${Object.entries(opts).map(([key,t])=>`<option value="${key}" ${key===state[k]?'selected':''}>${t}</option>`).join('')}</select></label>`).join('')}</div>
      <div id="series-chart" aria-live="polite"></div>
      <details class="raw"><summary>How to read the costs and groups</summary>
        <p>Every incoming play counts once, even if the goal is met. The full cost includes all extra trials, including unsuccessful attempts. The chart is based on recorded menus. Time spent reranking the earlier observations can increase. The two primary tests added about 1.9 milliseconds of planner CPU work per saved play on this machine. That figure is the median across three repetitions, excluding the browser and the SDK.</p>
        <p>Each order supplies every complete button sequence once. New to both excludes sequences already tried by either method in this block. Different priorities can make different incoming losses familiar. The two games share many histories. The ordering check does not make them independent player samples.</p>
      </details>
    </section>
    <article class="band"><div><span class="eyebrow">Version check</span><h2>Same buttons. Different results.</h2>
      <p>${series.control['spoon to neighbors'].lost} of 30 Spoon wins fail in Neighbors. In Sky Post, ${series.control['sky-5 to sky-6'].different} of 486 inputs change result between the two openings. Rerun the checks after a change.</p></div>
      ${more('probes','Follow one loss','action light')}</article>`
  function redraw(){
    const runs=series.examples.filter(run=>run.header.mechanic===state.game)
    const j=state.question
    const titles=['First question','Second question','Third question']
    const paths=runs[0].costs.map(row=>row[0])
    $('#series-picker').innerHTML=paths.map((path,k)=>`<button data-series-q="${k}" aria-pressed="${k===j}">
      <span>${titles[k]}</span><b>${digits(path)}</b></button>`).join('')
    const [first,,known]=runs[1].costs[j]
    const chosen=runs.map(row=>row.calls.filter(c=>c.arguments.request.action==='observe'&&
      trialSlots(c.result.report.original)===first))
    const witness=trialSlots(chosen[1].at(-1).result.report.fewest.path)
    const age=j===0?'Both start with an empty history.':known?'The second client had already tried this loss.':'Neither client had tried this loss before.'
    const msg=j===0?'Both clients find the same one-button fix.':
      j===1?'The earlier win is two edits away. To prove that two is the minimum, every one-button repair has to fail.':
      'The earlier win differs only at the last button. The supplied loss rules out zero changes.'
    $('#series-story').innerHTML=`<div class="duo">
      <div><div class="probe-line"><span>Loss</span>${replayTokens(first,first,'observed')}</div>
        <div class="probe-line"><span>Win</span>${replayTokens(witness,first,'observed')}</div></div>
      <p><b>${age}</b> ${msg}</p></div>`
    $('#series-results').innerHTML=chosen.map((calls,k)=>{
      const last=calls.at(-1),proof=last.result.report
      const n=proof.extra_used,solved=proof.status==='confirmed'
      const bg=solved?'done':'pending'
      return `<article class="sheet ${bg}" data-plays="${n}" data-confirmed="${solved}">
        <span class="eyebrow">${k?'With replay history':'Start fresh'}</span>
        <h2>${n===0?'No new replay':n===1?'One extra replay':n+' extra replays'}</h2>
        <p>${solved?'Proved the minimum.':'Budget spent. No proof.'} ${count(last.result.reused_at_start)} earlier results reused.</p>
        ${raw(calls[0],'First request and reply')}
        ${calls.length>1?raw(last,'Final request and reply'):''}
        </article>`
    }).join('')
    const packet=data.proofs.packets[state.game+'-'+(j+1)]
    const available=chosen[1].at(-1).result.distinct
    $('#series-evidence').innerHTML=`<div class="topline">
       <h3>Only ${packet.records.length} of ${available} recordings are necessary</h3>
       ${more('proof','Check a changed rule','quiet')}</div>
       <p>${packet.value===1?'The losing route and one winning edit settle this question.':'The proof contains the original loss, the two-button win and every one-button alternative. These 15 single edits all fail.'}
       The snapshot predates a later withdrawal in the demonstration.</p>
       ${raw(packet,'Historical proof and recording digests')}`
    const hold=runs[1].calls.slice(-2)
    $('#series-toggle').textContent=state.stop?'View earlier state':'Show withdrawal'
    $('#series-toggle').setAttribute('aria-expanded',String(state.stop))
    $('#series-dispute').innerHTML=state.stop?`<p><b>All three answers withdrawn.</b> Once the client questioned the reset, it reread the first report. The server returned no proof. The examples above are historical.</p>
      ${raw(hold,'Withdrawal and subsequent read')}`:
      '<p>The client can dispute the entire history. A conflicting menu or result also withdraws related answers. The server cannot detect a missing button that the caller consistently omits.</p>'
    bind('series-q',key=>{
      state.question=+key
      state.stop=false
      redraw()
      focusControl('[data-series-q="'+key+'"]')
    })
  }
  function chart(){
    const group=series.study[state.seed+'-'+state.priority][state.table]
    const row=group.counts[state.slice], full=group.counts.all
    const n=row.losses
    const a=row.isolated.proofs.at(-1),b=row.retained.proofs.at(-1)
    const isolated=group.incoming+full.isolated.cost,retained=group.incoming+full.retained.cost
    const summary=state.slice==='all'?'All incoming losses':'Losses new to both methods'
    $('#series-chart').innerHTML=`<div class="topline"><h3>${summary} · ${count(n)}</h3><strong>${pp((b-a)/n)}</strong></div>
      <div class="bars">${[a,b].map((v,i)=>`<div class="barrow"><span>${i?'With history':'Start fresh'}</span>
        <div><i class="${i?'grown':''}" style="width:${100*v/n}%"></i></div><b>${count(v)}</b></div>`).join('')}</div>
      <p>${count(row.gains)} additional proofs. ${count(row.regressions)} earlier proofs lost. ${count(row.retained.proofs[0])} answers needed no new play with history.</p>
      <div class="series-cost"><span class="eyebrow">Total plays &nbsp; / &nbsp; All incoming runs</span>
        <h2>${count(isolated)} ${arrow} ${count(retained)}</h2>
        <p>${count(isolated-retained)} fewer plays across ${count(group.incoming)} incoming runs, including those already won. This cost always covers the full sequence.</p></div>`
  }
  bind('series-rule',k=>{
    state.game=k
    state.stop=false
    all('[data-series-rule]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.seriesRule===k)))
    redraw()
  })
  $('#series-toggle').onclick=()=>{state.stop=!state.stop;redraw()}
  for(const key of ['priority','table','slice','seed']){
    $('#series-'+key).onchange=e=>{state[key]=e.target.value;chart()}
  }
  redraw()
  chart()
}
