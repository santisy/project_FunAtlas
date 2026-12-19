// Replay the instructions issued during the eight fixed-budget browser sessions.
const probes={pair:0,priority:'latest',step:16,table:'all',metric:'latest',budget:4}
const trialPriorities={latest:'Latest change',fewest:'Fewest edits'}
const trialNames={all:'All scenarios',neighbors:'Neighbors',spoon:'Spoon','sky-5':'Sky Post +5','sky-6':'Sky Post +6'}
const trialSlots=actions=>actions.map(a=>a.at(-1)).join('')
function replayTokens(path,compare,cls){
  return `<div class="probe-path ${cls}">${[...path].map((v,i)=>
    `<span class="${compare[i]!==v?'diff':''}">${esc(v)}</span>`).join('')}</div>`
}
function showExperiment(){
  const {runs,study}=data.replays
  const c=probes
  const trial=runs[2*c.pair+Number(c.priority==='fewest')]
  const limit=trial.observations.length-1
  c.step=Math.min(c.step,limit)
  root.innerHTML=`<div class="head"><span class="eyebrow">Recorded MCP session &nbsp; / &nbsp; Offline Chromium</span>
    <h1>What can one more replay prove?</h1>
    <p>A maker brings one loss. FunAtlas sees the buttons and the result, then asks the browser to try one more sequence. Move through the recorded requests to see what the evidence rules out.</p></div>
    <section class="sheet replay-config">
      <div class="topline">
        <label for="probe-start">Starting loss
          <select id="probe-start">${runs.filter((_,i)=>i%2===0).map((r,i)=>`<option value="${i}" ${c.pair===i?'selected':''}>${trialNames[r.header.mechanic]} · ${digits(r.start)}${r.suite==='extra'?' · Selected':''}</option>`).join('')}</select>
        </label>
        <div>Goal ${pills(trialPriorities,c.priority,'priority')}</div>
      </div>
      <p id="replay-label">${c.priority==='latest'?'Keep as many initial buttons as possible. Which is the last move you could change to save the run?':
        'Change as few buttons as possible, even if the first change comes early.'}
        ${trial.suite==='extra'?'This example was chosen after checking all outcomes.':'This starting loss was chosen before the budget test.'}</p>
      <div class="seek-row">
        <button class="subtle" id="probe-prev" aria-label="Previous request">←</button>
        <input id="probe-step" type="range" value="${c.step}" min="0" max="${limit}" aria-label="Extra rounds played">
        <button class="subtle" id="probe-next" aria-label="Next request">→</button>
        <output for="probe-step" id="extra-number"></output>
      </div>
      <div class="topline"><button class="quiet" id="probe-first">Start at the loss</button>
        <span class="caption">32 extra rounds allowed</span>
        <button class="quiet" id="probe-final">Last reply ${arrow}</button></div>
    </section>
    <div class="duo results replay-pair" id="probe-decision" aria-live="polite"></div>
    <section class="sheet replay-context">
      <h3>One recorded loss. Two ways to save it.</h3>
      <p>In Neighbors, take <b>1–1–2–1–1</b>. The latest change keeps the first two slots and wins with <b>1–1–3–1–3</b>. The smallest edit changes only the second slot to get <b>1–4–2–1–1</b>. The two questions give different answers.</p>
      <div class="topline"><button class="quiet" id="probe-selected">Inspect that comparison ${arrow}</button>
        <button class="quiet" id="probe-return">View the whole puzzle ${arrow}</button></div>
      <details class="raw"><summary>Which results were known in advance?</summary>
        <p>Four primary sessions started from 2–2–1–1–1. None found a win before reaching the limit. Four extra examples were selected later for the difference between goals. Three of those sessions settled their question. The eight sessions cover 219 resets including the initial attempts. No preference test was conducted.</p>
        <p>The untried count covers untested buttons across every menu seen so far. Every session ran the game through ordinary number keys. The separate server received only submitted controls, menus, success flags and identifiers. Replay assumes stable controls, full menus, the same reset and player control. A missing option can invalidate a proof. This page reads saved responses and does not run a live agent.</p>
        ${raw(trial.calls[0],'Inspect the original brief')}
        <p>A separate protocol test made 23 calls, including 13 intentionally rejected inputs. It checks malformed requests, old receipts, a different client and changes of brief. These are separate from the browser sessions.</p>
        ${raw(data.replays.checks,'Separate protocol checks · 13 expected rejections')}
      </details>
    </section>
    <article class="band"><div><span class="eyebrow">Repeat visits</span>
      <h2>What if this maker has played before?</h2>
      <p>Compare a fresh start with reusing earlier observations. Check why a changed rule forces a new test.</p>
      </div>${more('memory','Compare replay history','action light')}</article>
    <section class="sheet replay-study">
      <span class="eyebrow">Separate comparison &nbsp; / &nbsp; Archived game states</span>
      <h2>How far does the same budget go?</h2>
      <p>Each method starts from the same losses, one at a time. The chart counts how often it has a valid answer within your budget. Each replay starts from the beginning.</p>
      <div class="choice-picks">
        <label>Game<select id="probe-table">${Object.entries(trialNames).map(([k,v])=>`<option value="${k}" ${c.table===k?'selected':''}>${v}</option>`).join('')}</select></label>
        <label>Extra rounds per loss<select id="probe-budget">${study.budgets.map((n,i)=>`<option value="${i}" ${i===c.budget?'selected':''}>${n}</option>`).join('')}</select></label>
        <label>Evidence required<select id="probe-metric">${[['found','Find a win'],['latest','Prove the latest change'],['fewest','Prove the fewest edits']].map(([k,v])=>`<option value="${k}" ${k===c.metric?'selected':''}>${v}</option>`).join('')}</select></label>
      </div>
      <div id="budget-view" aria-live="polite"></div>
      <details class="raw"><summary>Read the comparison rules</summary>
        <p>Latest first tries unseen paths that match the longest starting part of the loss. Fewest first tries those that have changed the fewest slots so far. Both try the original later labels when legal. A method that proves one goal early can spend the remaining budget on the other.</p>
        <p>Ordered enumeration tries unobserved paths in button order. Random search picks one untried option among observed menus, then draws uniformly from later menus as it goes. Three seeds are shown separately. The same proof checks apply to all methods.</p>
        <p>Only evidence available at that point counted. We checked answers against the archived game tables after the search. These are four known scenarios from two games, with shared histories. Counts measure recovery and proof cost, never the frequency of human mistakes or the benefit of a hint.</p>
      </details>
    </section>`
  function turn(n){
    c.step=Math.max(0,Math.min(n,limit))
    $('#probe-step').value=String(c.step)
    $('#probe-prev').disabled=!c.step
    $('#probe-next').disabled=c.step===limit
    $('#extra-number').textContent=`${c.step} of ${limit} replays`
    const call=trial.calls[c.step+1],out=call.result
    const seen=trialSlots(call.arguments.request.run.path),success=call.arguments.request.run.terminal.won
    const b=out.bound,example=out[c.priority],next=out.next_run
    const closed=trialSlots(b.failed_prefix)
    const proof=trialSlots(example?.path||[])
    const title=out.status==='confirmed'?
      (c.priority==='latest'?`Move ${example.first_change} was the last chance.`:`${example.changes===1?'One change is':example.changes+' changes are'} enough.`):
      out.status==='budget_exhausted'?'The budget ran out.':'No winning route yet.'
    $('#probe-decision').innerHTML=`<article class="sheet">
      <div class="topline"><span class="eyebrow">${c.step?'Replay '+c.step:'Starting run'}</span>
        <span class="tag ${success?'ok':'miss'}">${success?'Both orders filled':'Incomplete order'}</span></div>
      <div class="probe-line"><span>Original</span>${replayTokens(trial.start,trial.start,'initial')}</div>
      <div class="probe-line"><span>Observed</span>${replayTokens(seen,trial.start,'seen')}</div>
      ${next?`<div class="probe-line"><span>Try next</span>${replayTokens(trialSlots([...next.prefix,...next.try_suffix]),trial.start,'proposal')}</div>`:''}
      <p class="caption">Color marks positions changed from the original. Repeated button numbers can serve different ingredients.</p>
      ${next?`<button id="play-next" class="action">See the next replay ${arrow}</button>`:''}
      ${raw(call,'Open this request and response')}
    </article>
    <article class="sheet replay-proof" data-status="${out.status}" data-step="${b.change_by}" data-count="${b.failed_endings}" data-edits="${b.at_least_edits}">
      <span class="eyebrow">${out.distinct_endings} endings observed · ${out.open_edges} untried options</span>
      <h2>${title}</h2>
      <p>${b.failed_endings===1?`The original run failed.`:`Every ending starting with <b>${digits(closed)}</b> fails. The browser checked all ${b.failed_endings}.`} Any win must differ by move <b>${b.change_by}</b> and change at least <b>${b.at_least_edits} ${b.at_least_edits===1?'button':'buttons'}</b> in total.</p>
      ${example?`<p>A verified win is <b>${digits(proof)}</b>. ${c.priority==='latest'?'The first change is as late as possible.':'The number of changes is minimal.'}</p>
        <button class="quiet" id="see-solution">Open the winning route ${arrow}</button>`:
        `<p>${next?'Another attempt could narrow this down.':'The trials did not establish whether a win exists.'}</p>`}
    </article>`
    if(next)$('#play-next').onclick=()=>{
      turn(c.step+1)
      focusControl(c.step<limit?'#play-next':'#probe-final')
    }
    if(example)$('#see-solution').onclick=()=>openGame(proof)
  }
  function openGame(path){
    const mode=trial.header.mechanic
    Object.assign(noodle,{mode,path,at:lastChance(data.losses.games[mode],path)?.step||5})
    location.hash='#timing'
  }
  function budget(){
    const sample=study.tables[c.table],n=sample.failures
    const methods=[['latest','Latest first'],['fewest','Fewest first'],['ordered','Button order'],['random1702','Random 1702'],['random1703','Random 1703'],['random1704','Random 1704']]
    $('#budget-view').innerHTML=`<p><b>${count(n)} losses</b> · ${count(sample.one_change)} could be fixed with one edit. In ${count(sample.conflict)} the fewest edits and the latest change cannot both be achieved.</p>
    <div class="bars">${methods.map(([k,label],i)=>{
      const value=sample.policies[k].counts[c.metric][c.budget]
      return `<div class="barrow" data-policy="${k}" data-total="${value}"><span>${label}</span><div><i class="${i<2?'grown':''}" style="width:${100*value/n}%"></i></div><b>${count(value)}</b></div>`
    }).join('')}</div>
    <p class="caption">${c.metric==='found'?'A single win may be enough to demonstrate a route. Searching in button order can find one quickly when that route comes early in the order.':
       c.metric==='latest'?'Proof requires a win and a complete check of the losing branch. A second win that keeps even one more initial button would overturn the claim.':
       'Proof requires an observed win and evidence that no untried branch can succeed with fewer changes. A single-button win already meets this test.'}</p>`
  }
  function rerender(selector){
    const y=$('.replay-config').getBoundingClientRect().top
    showExperiment()
    scrollBy(0,$('.replay-config').getBoundingClientRect().top-y)
    focusControl(selector)
  }
  bind('priority',key=>{c.priority=key;c.step=c.step===limit?32:c.step;rerender(`[data-priority="${key}"]`)})
  $('#probe-start').onchange=e=>{c.pair=Number(e.target.value);c.step=0;rerender('#probe-start')}
  $('#probe-step').oninput=e=>turn(Number(e.target.value))
  $('#probe-first').onclick=()=>turn(0)
  $('#probe-final').onclick=()=>turn(limit)
  $('#probe-prev').onclick=()=>turn(c.step-1)
  $('#probe-next').onclick=()=>turn(c.step+1)
  $('#probe-selected').onclick=()=>{Object.assign(c,{pair:2,step:32});showExperiment();$('.replay-config').scrollIntoView();focusControl('#probe-start')}
  $('#probe-return').onclick=()=>openGame(trial.start)
  $('#probe-table').onchange=e=>{c.table=e.target.value;budget()}
  $('#probe-budget').onchange=e=>{c.budget=Number(e.target.value);budget()}
  $('#probe-metric').onchange=e=>{c.metric=e.target.value;budget()}
  turn(c.step)
  budget()
}
