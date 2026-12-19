// Change any button in a five-input path. Every displayed state was observed in a browser.
const noodle={mode:'neighbors',path:'22111',at:3}
const digits=path=>[...path].join('–')
function dinerFace(ginger){
  return `<svg aria-hidden="true" class="kitten" viewBox="0 0 76 72" fill="none" stroke="#1c2541" stroke-width="2.6" stroke-linejoin="round" stroke-linecap="round">
    <path fill="${ginger?'#ffb853':'#a0c6ee'}" d="M9 34 8 11q1-7 7-3l15 11a65 65 0 0 1 17 0L62 8q5-4 6 1l-1 24c19 44-75 44-58 1Z"/>
    <path d="m15 24-1-9 8 7m40 2 1-9-8 7" fill="#fa918f" stroke="none"/>
    <path fill="#fff6e1" stroke="none" d="M21 53c-4-9 8-16 17-16s22 6 17 16-27 11-34 0Z"/>
    <path d="M24 36v4m28-4v4m-17 3h6l-3 3Zm3 4c-2 5-7 5-9 2m9-2c1 5 6 5 9 2M4 39l11 3M3 50l12-2m46-6 12-3m-12 9 12 2"/>
    ${ginger?'<path d="M33 19v5m5-6v8m5-7v5"/>':'<path fill="#fff6e1" stroke="none" d="m31 20 8-1 7 1-7 13Z"/>'}
  </svg>`
}
function orderTicket(state,cat){
  const needs=state[cat]
  return `<div class="order-ticket">${dinerFace(cat==='miso')}<div><b>${label(cat)}</b>
    <span>${needs.length?needs.map(esc).join(' · '):'Order filled ✓'}</span></div></div>`
}
function lastChance(game,path){
  const states=game.states
  const step=[1,2,3,4,5].find(i=>!states[path.slice(0,i)].wins)
  if(!step)return null
  const before=path.slice(0,step-1),after=path.slice(0,step)
  const proof=game.conflicts.rows[after]
  const same=[...'1234'].map(v=>before+v+path.slice(step)).filter(s=>states[s].wins)
  return {step,before,after,solution:same[0]||states[before].example,same,proof}
}
function stationMenu(game,path,at){
  const prefix=path.slice(0,at-1), current=game.states[prefix], picked=Number(path[at-1])-1
  const card=current.options[picked]
  const spoon=current.scoop
  const other=(picked+1)%4
  const unswapped=current.options.map(k=>k.food)
  const next=game.states[prefix+(picked+1)]
  const motion=at===5?'This is the last serving. There is no next hand.':
    spoon?`${esc(card.food)} goes onto the spoon. ${esc(spoon)} takes its place on card ${picked+1}.`:
      `Cards ${picked+1} and ${other+1} trade places. Card ${picked+1} now holds ${esc(unswapped[other])}.`
  function slots(names){
    return `<div class="seat-list">${names.map((s,i)=>`<span class="${(i===picked||(!spoon&&i===other))?'moved':''}"><small>${i+1}</small>${esc(s)}</span>`).join('')}</div>`
  }
  return `<section class="sheet noodle-menu">
    <div class="topline"><h2>Before move ${at}</h2><span class="tag">${spoon?'Spoon · '+esc(spoon):'Right neighbor · 4 wraps to 1'}</span></div>
    <p>The tickets show what is left to serve. A ✓ below means that serving fills one item.</p>
    <div class="tickets">${orderTicket(current,'miso')}${orderTicket(current,'nori')}</div>
    <p class="menu-prompt">${spoon?'Each card names two servings. Its ingredient feeds one cat. The spoon feeds the other.':'Miso gets your card. Nori gets the next card to the right.'}</p>
    <div class="serve-grid">${current.options.map((k,i)=>{
      const after=game.states[prefix+(i+1)]
      return `<button data-serve="${i+1}" aria-pressed="${i===picked}" data-wins="${after.wins}">
        <b><i>${i+1}</i>${esc(k.food)}</b>
        ${['miso','nori'].map((name,j)=>`<span>${label(name)} <strong>${esc(k[name])} ${k.helped[j]?'✓':'· extra'}</strong></span>`).join('')}
        <small class="${after.wins?'can':'cannot'}">${after.wins?after.wins+' winning '+(after.wins===1?'route':'routes'):'No winning route'}</small>
        </button>`
    }).join('')}</div>
    <p class="caption">${count(4**(5-at))} possible ending${at===5?'':'s'} per card. Selecting a card replaces this move and keeps the other button numbers.</p>
    <section class="serving-result">
      <b>${esc(card.miso)} for Miso · ${esc(card.nori)} for Nori</b>
      <p>${motion}</p>
      ${at<5?`<span class="eyebrow">Next hand</span>${slots(next.options.map(k=>k.food))}`:''}
    </section>
  </section>`
}
function kitchenFinding(game,path,loss){
  if(!loss)return `<div class="victory-note"><span class="eyebrow">Both orders complete</span>
    <h2>Two happy cats!</h2><p>All five choices kept a win possible. Change a move to see where this could have turned into a loss.</p></div>`
  const {step,after,proof,same,solution}=loss
  const why={
    together:'Each order can still be filled separately. No single ending fills both.',
    miso:'Miso’s order can no longer be filled. Nori’s can.',
    nori:'Nori’s order can no longer be filled. Miso’s can.',
    both:'Neither cat can finish its order from here.'
  }
  const witnesses=['miso','nori'].filter(k=>proof[k])
  return `<span class="eyebrow">Loss · First irreversible move</span>
    <h2>Move ${step} was the last chance.</h2>
    <p>After ${digits(after)}, ${proof.endings===1?'the game is over.':`all ${proof.endings} endings miss at least one order.`}
    ${step===5?'A final preview could still help before this choice.':'A hint on the last move would arrive too late.'}</p>
    ${noodle.at!==step?`<button id="go-to-loss" class="subtle">Inspect move ${step} ${arrow}</button>`:''}
    <div class="rescue">
      <span>One winning sequence</span>
      <strong>${digits(solution)}</strong>
      <p>${same.length?'Changing just this move is enough. Keep the other button numbers.':
      'You also need to change a later move. Repeating all the later buttons still loses.'}</p>
      <button class="action" data-solution="${solution}">Load the win ${arrow}</button>
    </div>
    <h3>Which orders are still possible?</h3>
    <p>${why[proof.cause]}</p>
    ${witnesses.length?`<div class="witness-grid">${witnesses.map(k=>`<button class="subtle" data-proof="${proof[k]}">${label(k)} only · ${digits(proof[k])} ${arrow}</button>`).join('')}</div>`:''}
    <details class="raw"><summary>See ${proof.endings===1?'the ending':`all ${proof.endings} endings`} after ${digits(after)}</summary>
    <div class="ending-list">${Object.entries(game.states).filter(([p])=>p.length===5&&p.startsWith(after)).sort(([a],[b])=>a.localeCompare(b)).map(([p,node])=>{
      const missed=['miso','nori'].filter(k=>node[k].length).map(label).join(' + ')
      return `<button data-proof="${p}"><strong>${digits(p)}</strong><span>Missing · ${missed}</span></button>`
    }).join('')}</div></details>`
}
function timingReport(){
  const {mode,path,at}=noodle
  const book=data.losses, game=book.games[mode], loss=lastChance(game,path)
  const final=game.states[path], counts=game.counts
  const brief=mode==='neighbors'?'Swap neighbors':'Trade with the spoon'
  const results=book.client.calls
  const client=results[mode==='neighbors'?2:22]
  root.innerHTML=`<div class="head"><span class="eyebrow">Midnight Noodle Club &nbsp; / &nbsp; Recorded playtest</span>
    <h1>When could you still save dinner?</h1>
    <p>Fill two orders in five moves. Start with the recorded loss. Select a move, then try a different card or load a winning route. The same button can serve different food after an earlier change.</p></div>
    <div class="topline diner-type">${pills({neighbors:'Swap neighbors',spoon:'Trade with the spoon'},mode,'mechanic')}
      <button id="original-loss" class="subtle">Reset to 2–2–1–1–1</button>
    </div>
    <section class="sheet moves">
      <div class="topline"><h3>${esc(brief)}</h3><b class="${loss?'cannot':'can'}">${loss?'Incomplete order':'Both orders filled'}</b></div>
      <div class="move-row">${[...path].map((slot,i)=>{
        const end=game.states[path.slice(0,i+1)]
        const tag=loss?.step===i+1?'Last chance':end.wins?'Win open':'Too late'
        return `<button class="${loss?.step===i+1?'last-move':''}" data-turn="${i+1}" aria-pressed="${at===i+1}">
          <span>Move ${i+1}</span><b>Card ${slot}</b><small>${i===4&&end.wins?'Won':tag}</small></button>`
      }).join('')}</div>
      <div class="after-route"><strong>After move 5</strong><span>${['miso','nori'].map(k=>`${label(k)} ${final[k].length?'still needs '+final[k].map(esc).join(', '):'is full'}`).join(' · ')}</span></div>
    </section>
    <div class="layout noodle-grid">
      ${stationMenu(game,path,at)}
      <aside class="sheet" id="last-call" aria-live="polite" data-before="${loss?.step??0}" data-attempt="${path}">
        ${kitchenFinding(game,path,loss)}
      </aside>
    </div>
    <section class="band">
      <div><span class="eyebrow">With a limited budget</span>
        <h2>What if you have only one loss?</h2>
        <p>Follow the first recorded request and watch the browser try one extra sequence at a time. The server has no table of possible wins.</p>
      </div>${more('probes','Follow the replay test','action light')}
    </section>
    <div class="duo results">
      <article class="sheet">
        <span class="eyebrow">Across all ${count(counts.failures)} losing routes · ${esc(brief)}</span>
        <h2>When did a win slip away?</h2>
        <p>Each bar counts losses by the last move that could still change the outcome. Choose differently on that move and a winning route exists.</p>
        <div class="bars">${[1,2,3,4,5].map(n=>{
          const total=counts.closing_move[n]||0
          return `<div class="barrow"><span>Move ${n}</span><div><i class="grown" style="width:${100*total/counts.failures}%"></i></div><b>${total}</b></div>`
        }).join('')}</div>
        <p class="caption">Only ${Object.values(counts.same_suffix).reduce((a,b)=>a+b)} of these losses can be saved by changing just the card at the last chance and repeating all later button numbers.</p>
      </article>
      <article class="sheet">
        <span class="eyebrow">A test for the maker</span>
        <h2>Do the check marks tell the whole story?</h2>
        <p>${mode==='neighbors'?
        'After 2–2, card 1 credits both cats, yet every ending after that card loses. Only card 4 keeps a way to win. A maker could test whether players can predict where the Chili will move.':
        'After card 2, each next card earns one new match. Choosing 2 again still rules out all 64 endings. A maker could test whether players understand which food will be on the spoon.'}</p>
        <p>Both versions have 30 winning sequences out of 1,024. We used ordinary keyboard controls on one fixed puzzle per version. The counts do not measure how often people will win or what they understand.</p>
        ${raw(client,'Original MCP example · 2–2–1–1–1')}
        ${raw(counts,'See progress over one to five moves')}
      </article>
    </div>
    <section class="sheet">
      <h3>What the maker asked the tool to check</h3>
      <p>For a recorded loss, find the last decision where a change could still save it. Verify each order separately and together. Check how far a progress score looks ahead. This scripted client also proposed the wrong goal, removed a winning route and tried a stale build. The tool had to withhold those conclusions.</p>
      <p class="caption">This local reader recalculates the displayed sequence from archived states. The following log records a separate two-client test. It contains 23 calls with 7 deliberate rejections. Large inputs are represented by their counts and SHA-256 digests.</p>
      <details class="raw client-log"><summary>Read the 23 client exchanges</summary>
        <div></div>
      </details>
    </section>`
  const log=$('.client-log')
  log.ontoggle=()=>{
    if(log.open&&!$('details',log))$('div',log).innerHTML=results.map((r,i)=>raw(r,
      `${i+1} · Client ${r.client} · ${r.tool}${r.result.error?' · Expected rejection':''}`)).join('')
  }
  function change(update,target,anchor){
    const y=anchor?$(anchor).getBoundingClientRect().top:null
    Object.assign(noodle,update)
    timingReport()
    if(anchor)scrollBy(0,$(anchor).getBoundingClientRect().top-y)
    else $('.moves').scrollIntoView({block:'start'})
    focusControl(target)
  }
  function reset(rule,route='22111',source){
    const turn=lastChance(book.games[rule],route)?.step||5
    change({path:route,mode:rule,at:turn},source||`[data-turn="${turn}"]`,source?'.diner-type':null)
  }
  $('#original-loss').onclick=()=>reset(mode,'22111','#original-loss')
  bind('mechanic',v=>reset(v,path,`[data-mechanic="${v}"]`))
  if($('#go-to-loss'))$('#go-to-loss').onclick=()=>reset(mode,path)
  bind('turn',v=>change({at:+v},`[data-turn="${v}"]`,'.moves'))
  bind('serve',v=>change({path:path.slice(0,at-1)+v+path.slice(at)},`[data-serve="${v}"]`,'.noodle-menu'))
  bind('solution',p=>reset(mode,p))
  bind('proof',p=>reset(mode,p))
}
