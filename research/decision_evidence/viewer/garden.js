// Replay submitted measurements only. Each scenario has its own brief and receipt.
const harvest={plan:'extra',value:'both'}
function harvestIcon(kind){
  const radish=kind==='radish'
  return `<svg aria-hidden="true" viewBox="0 0 124 106" stroke="#202443" stroke-width="3" stroke-linecap="round" stroke-linejoin="round">
    <ellipse cx="63" cy="97" rx="43" ry="6" stroke="none" fill="#283357" opacity=".12"/>
    ${radish?`<g transform="rotate(17 62 56)">
      <path fill="#58d5b1" d="M58 45C48 35 29 33 32 22S50 17 56 28C48 15 54 0 64 6Q76 9 67 28C83 6 103 17 93 30L70 44Z"/>
      <path fill="#fffaf0" d="M39 53Q27 75 59 88L63 100Q107 56 77 43Z"/>
      <path fill="#ff7583" d="M34 62Q31 38 57 37Q97 36 90 65C80 74 55 70 34 62Z"/>
      <path d="M45 53q1-5 10-6M69 21l-5 14m-13-9 9 8" fill="none"/>
    </g>`:`<path fill="#5cc4a8" d="M54 37q6-13-7-24l15-6q12 12 8 30Z"/>
      <path d="M67 20q12-15 22-1t-8 6" fill="none"/>
      <rect x="12" y="31" width="102" height="60" rx="27" fill="#ffc34b"/>
      <rect x="28" y="29" width="70" height="64" rx="28" fill="#ffa54b"/>
      <ellipse cx="63" cy="61" rx="17" ry="33" fill="#ffbc4e"/>
      <path fill="none" d="M58 42q-3 6-3 14M37 46q-3 6-3 14" stroke="#fff5bc" stroke-width="4"/>`}
  </svg>`
}
function gardenPlans(){
  const {plan,value}=harvest
  const tape=data.garden, session=tape.cases[plan], tree=tape.calls[session.menu]
  const call=tape.calls[session.probes[value]], response=call.result
  const status=response.status
  const rows=tree.arguments.tree.positions
  const scenarios={equal:'Same outcome',slower:'Slower squash',extra:'Extra baskets',unknown:'Missing result'}
  const objectives={both:'Amount + time',order:'Stop at four',yield:'Amount only',time:'Time only'}
  const lens={
    both:'More baskets are useful. Earlier is better, too.',
    order:'Only four baskets can be used. Once the order is full, sooner is better.',
    yield:'Every extra basket counts. Time does not affect this comparison.',
    time:'Fill the order as early as possible. Extra baskets have no value here.'
  }[value]
  const equal=status==='same_outcomes', split=status==='split', gap=status==='incomplete'
  const best=response.cover_all[0]
  const title=gap?'We still need the squash result.':split?'Two more baskets cost a day.':
    equal?'The plans tie on this measure.':`${label(best)} retains the best result.`
  const explain=gap?'The menu lists squash, but that branch was never measured. Check its harvest and elapsed time before comparing plans.':
    split?'Radish finishes sooner. Squash yields more. Drop either plan and one of those outcomes disappears. Whether the extra day matters depends on the player’s next task.':
    equal?(plan==='equal'?'The two buttons change neither yield nor finish time. That meets the maker’s reason for reconsidering the change. Other differences could still matter.':
      'Both deliver four baskets. Ignoring time hides the extra day required by squash.'):
    best==='squash'?'Squash gives two extra baskets. This comparison leaves out the extra day the player spends waiting.':
    plan==='slower'?'Radish fills the same order a day earlier. These two quantities give no advantage to squash.':
      'Radish meets the order a day earlier. The two extra baskets from squash do not improve the selected result.'
  function crop(type){
    const observation=rows.find(r=>r.path[0]===type)?.state
    const n=observation?.harvest.value, days=observation?.elapsed.value
    const tally=response.options.find(row=>row.action===type)?.example?.counted.harvest?.value
    const included=tally??(value==='time'?0:n)
    return `<article class="harvest-card ${type}">
      <h3>${label(type)}</h3>${harvestIcon(type)}
      ${observation?`<div class="yield" aria-hidden="true">${Array.from({length:n},(_,i)=>`<i class="${i<included?'':'unused'}"></i>`).join('')}</div>
      <b>${n} baskets</b>
      <span>${days} days</span>
      <small>${tally!==undefined&&tally!==n?`${tally} baskets counted`:value==='time'?'Amount ignored':value==='yield'?'Time ignored':'Measured harvest'}</small>`:
      '<div class="yield"></div><b>Unknown</b><span>No run</span><small>Missing observation</small>'}
    </article>`
  }
  root.innerHTML=head('After automation · Fictional farm','Do both crop plans matter?',
    'The worker has waited for an empty field. The farm has an order for four baskets. Change the measurements or the value of extra food and see what happens to the choice.')+
  `<div class="layout crop-lab">
    <article class="sheet">
      <span class="eyebrow">1 &nbsp;/&nbsp; Choose a test</span>
      ${pills(scenarios,plan,'plot-case')}
      <div class="harvest-grid">${crop('radish')}${crop('squash')}</div>
      <p class="caption">Invented measurements from an empty plot. A missing branch stays unknown. These values describe no published game.</p>
      ${raw(tree.arguments.tree,'Read the submitted observations')}
    </article>
    <article class="sheet" id="garden-verdict">
      <span class="eyebrow">2 &nbsp;/&nbsp; What should count?</span>
      ${pills(objectives,value,'value')}
      <p>${lens}</p>
      <section class="harvest-call ${gap?'gap':''}" data-consequence="${esc(status)}" aria-live="polite">
        <h2>${title}</h2><p>${explain}</p>
      </section>
      ${raw(call,'Inspect this exchange · Call '+(session.probes[value]+1))}
    </article>
  </div>
  <section class="band">
    <div><span class="eyebrow">An example from a recorded game</span>
      <h2>Same winning distances. Different ways to lose.</h2>
      <p>With two flights left, Balloon and Sun Sail can each finish at 23 or 24 km. Only one still allows a missed delivery. Find that route.</p></div>
    <a href="#tradeoffs" class="action light" id="garden-flight">Try the flight ${arrow}</a>
  </section>
  <article class="sheet">
    <div class="topline"><h3>What changed since the sowing test?</h3>${more('farm','Return to the farm test','quiet')}</div>
    <p>The earlier client checked the number of plans and preserved crops. Its maker would reconsider if both plans led to the same harvest and cost. Here, cost is measured in days. Neither check establishes the player’s preferences.</p>
    <p class="caption">A separate pair of local MCP clients used 40 calls including 11 deliberate rejections. No choice here edits that earlier session or restores a challenged reference.</p>
    <details class="raw"><summary>Inspect all 40 calls</summary>${tape.calls.map((r,i)=>raw(r,`${i+1} · Client ${r.client} · ${r.tool}${r.result.error?' · Expected rejection':''}`)).join('')}</details>
  </article>`
  function update(key,id,value){
    const target='[data-'+id+'="'+value+'"]'
    const y=$(target).getBoundingClientRect().top
    harvest[key]=value
    gardenPlans()
    scrollBy(0,$(target).getBoundingClientRect().top-y)
    focusControl(target)
  }
  bind('value',v=>update('value','value',v))
  bind('plot-case',v=>update('plan','plot-case',v))
  $('#garden-flight').onclick=showRisk
}
