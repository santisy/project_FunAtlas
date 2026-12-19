const flight={mode:'5',prefix:data.paths['5'].first_unique,show:false}
function buttons(mode, prefix, show, start=false){
  const nodes=data.sky[mode], current=nodes[prefix]
  return current.menu.map((card,i)=>{
    const k=prefix+(i+1), n=nodes[k], outcome=data.paths[mode].positions[k]
    const gift=prefix.length===2
    const action=gift?'Add '+named(card):named(card)
    const distance=signed(n.distance-current.distance)
    const fuel=signed(n.fuel-current.fuel)
    const desc=gift?card.label.split('flights. ')[1]:''
    const hint=gift?desc:card.text.match(/fuel (.+)$/)?.[1]||''
    return `<button class="card ${show?(outcome.won?'possible':'closed'):''}" data-${start?'first':'fly'}="${i+1}">
      <span><b>${esc(action)}</b><small>${i+1}</small></span>
      ${gift?'<span>No cost</span>':`<strong>${distance} km</strong><span class="amount">${fuel} fuel</span>`}
      ${!start?`<span class="hint">${esc(hint)}</span>`:''}
      ${show?`<span class="future">${outcome.won?'Can deliver':'No delivery'}<br>Max ${outcome.furthest} km</span>`:''}</button>`
  }).join('')
}
function routeLabels(nodes,p){
  return [...p].map((n,i)=>named(nodes[p.slice(0,i)].menu[Number(n)-1]))
}
function play(){
  const {mode,prefix:p,show}=flight
  const evidence=data.paths[mode], n=data.sky[mode], node=n[p], prev=n[p.slice(0,-1)]
  const summary=evidence.positions[p], remaining=22-node.distance
  const terminal=node.result!==null, gift=p.length===2, won=node.result==='delivered'
  const receipt=won?'Mail delivered':`Short by ${remaining} km`
  const what=terminal?receipt:gift?'Add one card':remaining>0?`${remaining} km to go`:'Target reached'
  const plan=terminal?'This ending comes from the browser receipt.':gift?'Keep one card for the last three flights. This choice costs no fuel or flight.':'Choose a card to fly. Reach 22 km before flights run out. Each card shows how far you fly and how your fuel changes.'
  const conditional=evidence.hints.rows.find(t=>t.after===p && t.result==='conditional')
  const title=mode==='5'?'5 km opening':'6 km opening'
  const path=routeLabels(n,p)
  const stats=evidence.report
  const sample=terminal ? '' : `<div class="hand">${buttons(mode,p,show)}</div>`
  const tally=summary.won===0 ? 'No recorded continuation reaches 22 km.' :
    `${count(summary.won)} of ${count(summary.endings)} continuations reach 22 km.`
  const spotlight=show&&!terminal?`<aside class="note ${summary.won?'':'warning'}">
    <b>${tally}</b><p>Furthest route · ${routeLabels(n,summary.best).slice(p.length).map(esc).join(' → ')} · ${summary.furthest} km</p></aside>`:''
  root.innerHTML=`<div class="sectionline"><h1>Flight replay</h1>${pills({'5':'5 km opening','6':'6 km opening'},mode,'build')}</div>
    <div class="layout">
      <section class="postcard game"><div class="stamp"><span class="micro">Sky Post &nbsp; / &nbsp; ${title}</span>
      <span class="tag">${node.left} ${node.left===1?'flight':'flights'} left</span></div>
      ${skyIllustration(node.distance)}
      <div class="mailer">
        <div class="counters"><div><b>${node.distance}</b> / 22 km</div><div class="meter"><i style="width:${Math.min(node.distance/22*100,100)}%"></i></div><div><b>${node.fuel}</b> fuel</div></div>
        <div aria-live="polite"><h2>${what}</h2><p>${plan}</p></div>
        ${sample}
        ${terminal?`<div class="ending"><b>${won?'Reached':'Final distance'} · ${node.distance} km</b>
        <button class="action" data-jump="${evidence.first_unique}">Try the fork again</button></div>`:''}
        ${spotlight}
        ${conditional?`<div class="note"><b>One condition matters.</b><p>The previous card previewed ${esc(label(conditional.named))}. That option is available only if you add it now. The other choice changes your hand.</p></div>`:''}
        <div class="row actions">
          <button class="subtle" data-jump="${p.slice(0,-1)}" ${!p?'disabled':''}>← Undo</button>
          <button class="subtle" data-jump="">Restart</button>
          ${terminal?'':`<button class="switch" id="future" aria-pressed="${show}">${show?'Hide':'Reveal'} outcomes</button>`}
        </div>
      </div></section>
      <aside class="sheet notebook">
        <span class="eyebrow">Recorded path</span>
        <h2>${path.length?`${path.length} of 6 choices`:'From the start'}</h2>
        <p class="caption">Return to any step by selecting it.</p>
        <div class="route"><button data-jump="" aria-pressed="${!p}">Start <small>0 km · 4 fuel</small></button>
        ${path.map((s,i)=>{
          const key=p.slice(0,i+1), a=n[key]
          return `<button data-jump="${key}" aria-pressed="${i===path.length-1}">${i===2?'Add ':''}${esc(s)}<small>${a.distance} km · ${a.fuel} fuel</small></button>`
        }).join('')}</div>
        ${p?`<details class="raw"><summary>Last card before the move</summary>
            <p>${esc(prev.menu[Number(p.slice(-1))-1].label)}</p></details>`:''}
        <div class="row"><button class="quiet" data-jump="${evidence.first_unique}">Load the two-flight fork</button>
        <button class="quiet" data-jump="11">Inspect a conditional hint</button></div>
        <div class="row">${more("clarify","Try a follow-up question","quiet")}
        <a id="compare-here" class="quiet" href="#tradeoffs">Compare the ${terminal?'last':'next'} moves ${arrow}</a></div>
        <p class="caption">Reconstructed from public buttons in the bundled demo. No live game, voting or network requests.</p>
      </aside>
    </div>
    <div class="sectionlabel"><span>What the browser found</span><span>${title}</span></div>
    <div class="trio">
     <article class="sheet"><span class="big">${stats.root.reached}<small> / ${stats.root.reached+stats.root.missed}</small></span><h3>Successful paths</h3><p>Each action history counts once. Real players may choose very differently.</p></article>
     <article class="sheet"><span class="big">${stats.unique_best_closes}</span><h3>Costly short-term leads</h3><p>One card travels furthest now but closes all winning routes. A further ${stats.tied_best_includes_closed} cases have tied leaders.</p></article>
     <article class="sheet"><span class="big">${evidence.hints.statements.conditional}<small> / ${evidence.hints.rows.length}</small></span><h3>Conditional previews</h3><p>The named card may depend on the next choice. Measuring confusion would require players.</p></article>
    </div>
    <article class="sheet"><h3>Scope of this check</h3><p>Each opening has 733 prefixes and 486 final receipts, checked in Chromium at 1366 × 990. We verified immediate counters, visible deltas, the free choice and the target. The forward-hint and path analyses were exploratory. The opening names identify the first Express distance without relying on randomized A/B labels.</p>
    <p>Use the observed tree to test a specific change. For example, compare the current hint with “If you add Balloon” before card selection. Keep the numbers fixed and ask players to predict both available paths before a move. This proposed test has not run.</p>
    ${raw({checks:data.browser[Number(mode)-5],position:summary,controls:node,receipt:stats.receipt},'Check this observation')}</article>`
  bind('build',x=>{flight.mode=x;flight.prefix=data.paths[x].first_unique;play();focusControl('[data-build="'+x+'"]')})
  bind('jump',x=>{flight.prefix=x;play();focusControl('[data-fly]')})
  bind('fly',x=>{flight.prefix+=x;play();focusControl(flight.prefix.length===6?'.ending button':'[data-fly]')})
  $('#compare-here').onclick=()=>{flightCheck.mode=mode;flightCheck.prefix=terminal?p.slice(0,-1):p;flightCheck.probe='delivered'}
  if ($('#future')) $('#future').onclick=()=>{flight.show=!show;play();focusControl('#future')}
}
