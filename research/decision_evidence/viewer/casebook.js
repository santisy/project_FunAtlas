const topics = {
  idle: 'Idle', deckbuilder:'Deckbuilding', puzzle:'Puzzles', management:'Management',
  tabletop:'Tabletop', arcade:'Arcade'
}
const readings = [
  {slots:[83,129,29],headline:'What do I get to decide after the farm runs itself?',
    link:'Try the farm test',
    fork:'One account describes a shift toward planning. Another describes waiting to finish. A third reports a condition on empty fields. Those can all be true in different versions or at different stages.',
    check:'First test empty, partly planted and full fields. Then hold income constant and compare two crop plans. If both produce the same harvest and cost, count the decisions again.'},
  {slots:[72,138,174],headline:'Does the clock belong on the first attempt?',
    fork:'One player sees replay value in optimizing a solution. Two others report pressure from limits. A personal best and a gate to more puzzles create different stakes.',
    check:'Let the first solve unlock the next puzzle. Offer a timed rematch afterwards. Track abandoned first solves and voluntary retries separately. Fewer attempts at either stage would weaken the proposal.'},
  {slots:[9,16,27,62],headline:'How much of a turn does a regional card tax consume?',
    fork:'The rule describes a shared energy budget. Several accounts object to the cost of bringing cards across regions. The number and effect need to be checked in the intended build.',
    check:'Reuse one hand and board in two regions. List legal move–card sequences at each cost. Keep the surcharge only if movement and a useful follow-up are both still affordable in the states you want to protect.'},
  {slots:[36,155],headline:'Is the recommendation wrong, or is a book missing?',
    fork:'One customer appeared to reject a plausible genre match. A different account found a suitable book after switching languages. The reports leave both stock and matching logic in play.',
    check:'Pin the request and inventory IDs. Change only the locale. Compare the available titles and accepted IDs separately before adjusting hints. If both sets stay constant, look at how the request is worded.'},
  {slots:[85,106,123],headline:'Can a scoring rule make a landscape harder to enjoy?',
    fork:'One account describes a strong payoff for matching every edge. Other accounts describe the cost of an accidental placement or a conflict between scoring and visual composition.',
    check:'Reuse the same tile sequence. Compare a rotation preview with a one-step undo. Separate mistaken placements from deliberate choices that trade score for appearance. An undo alone cannot resolve the latter.'},
  {slots:[53,69,82,152],headline:'Is the hard part aiming or hearing the result?',
    fork:'Precise input is part of the appeal for one player. Others describe abrupt movement or inconsistent hits. A separate account values sound that follows the player’s input.',
    check:'Use the same note sequence. Test a wider pitch window and an immediate sound cue independently. Compare missed notes at a fixed cursor position before changing chart difficulty.'},
  {slots:[181],headline:'Four classes or six?',
    fork:'The rule and a player report give different class counts. Both describe a choice of two backpacks per class. A publication date cannot identify the build that player saw.',
    check:'Check the roster in the target build before hard-coding a class count. Exercise the two starting choices for each class that actually exists.'}
]
const records=data.connections.cards, connections=data.connections.links
const bySlot=new Map(connections.map(r=>[r.slot,r]))
const guides=new Map(readings.map(v=>[bySlot.get(v.slots[0]).rule,v]))
const cases={query:'',genre:'',focus:bySlot.get(83).rule,featured:false}
const grouped=new Map()
for(const c of connections){
  if(!grouped.has(c.rule))grouped.set(c.rule,[])
  grouped.get(c.rule).push(c)
}
const guideRank=k=>[...guides.keys()].indexOf(k)<0?99:[...guides.keys()].indexOf(k)
const allCases=[...grouped.keys()].sort((a,b)=>guideRank(a)-guideRank(b)||
  records[a].game.localeCompare(records[b].game,'en')||a.localeCompare(b,'en'))
function jumpCase(slot){
  Object.assign(cases,{focus:bySlot.get(slot).rule,query:'',genre:'',featured:false})
  if(location.hash==='#cases')casebook()
  else location.hash='#cases'
}
function caseReference(c,position) {
  const p=records[c.player]
  return `<section class="account" data-member="${c.slot}">
    <div class="topline"><span class="eyebrow">${String(position+1).padStart(2,'0')} / ${p.channel==='discussion'?'Discussion':'Player review'}</span><span class="code">${esc(p.date)}</span></div>
    <p class="body">${esc(p.statement)}</p>
    ${p.channel==='discussion'?`<p class="caption">${esc(p.limitation)}</p>`:''}
    <details class="inline-evidence"><summary>View source &amp; connection</summary>
      <p><b>Reviewed overlap</b> · ${esc(c.operation)}</p>
      <p class="caption">${esc(p.limitation)}</p>
      ${provenance(p)}
      <p class="caption">Connection receipt<code>${esc(c.receipt)}</code></p>
    </details></section>`
}
function showCase(){
  const terms=cases.query.trim().toLowerCase().split(/\s+/)
  const filtered=allCases.filter(k=>{
    const rule=records[k], rows=grouped.get(k)
    if((cases.genre&&cases.genre!==rows[0].genre)||(cases.featured&&!guides.has(k)))return false
    const combined=[rule.game,rule.app,k,rule.statement,...rows.flatMap(r=>[r.player,r.operation,records[r.player].statement])].join(' ').toLowerCase()
    return terms.every(s=>combined.includes(s))
  })
  const menu=$('#case-menu'), detail=$('#case-detail')
  const focus=filtered.includes(cases.focus)?cases.focus:filtered[0]
  const active=filtered.find(k=>k===focus)
  $('#case-count').textContent=filtered.length+' rules · '+filtered.reduce((n,k)=>n+grouped.get(k).length,0)+' links'
  menu.innerHTML=filtered.map(k=>{
    const rows=grouped.get(k), guide=guides.get(k)
    return `<button data-group="${esc(k)}" aria-pressed="${active===k}">
      <b>${esc(records[k].game)}</b>
      <span>${esc(guide?.headline||rows[0].operation)}</span>
      <small>${esc(topics[rows[0].genre])} · ${rows.length} ${rows.length===1?'link':'links'}${guide?' · Example':''}</small>
    </button>`
  }).join('')
  if(!active){
    detail.innerHTML=`<h2>No groups in this selection</h2><p>Try one action or remove a filter. This view covers 80 rule summaries. A missing link here says little about the rest of the game.</p><button class="subtle bottom" id="reset-case">Reset search</button>`
    $('#reset-case').onclick=()=>jumpCase(83)
    return
  }
  cases.focus=active
  const guide=guides.get(active), rule=records[active]
  const priority=c=>{const i=guide?.slots.indexOf(c.slot);return i>=0?i:100}
  const rows=[...grouped.get(active)].sort((a,b)=>priority(a)-priority(b))
  detail.innerHTML=`<div class="topline"><span class="eyebrow">${esc(topics[rows[0].genre])} · ${esc(rule.game)}</span><span class="tag">${rows.length} ${rows.length===1?'account':'accounts'}</span></div>
    <h2>${esc(guide?.headline||rows[0].operation)}</h2>
    <section class="rule-box">
      <div class="topline"><span class="eyebrow">Wikipedia · Rule summary</span><span class="code">${esc(rule.date)}</span></div>
      <p class="body">${esc(rule.statement)}</p>
      <details class="inline-evidence"><summary>Revision, attribution &amp; receipt</summary>${provenance(rule)}</details>
    </section>
    ${rows.map(caseReference).join('')}
    ${data.triads.rows.some(t=>rows.some(r=>t.link===r.receipt))?'<button class="quiet" id="third-source">Check developer updates for this rule →</button>':''}
    ${guide?`<div class="note case-check"><span class="eyebrow">Illustrative design question</span>
      <p>${esc(guide.fork)}</p><h4>What to test in your own build</h4><p>${esc(guide.check)}</p>
      ${guide.link?more('farm',guide.link):''}</div>`:''}
    <p class="caption">Dates belong to the sources. Version overlap is unknown. A single account cannot establish frequency or cause. The operation label is an editorial aid. Cite each dated record separately.</p>
    <details class="raw"><summary>Request this group over MCP</summary><pre>${esc(JSON.stringify({name:'find_rule_experiences',arguments:{request:{key:active}}},null,2))}</pre><p>Enable the local lab with <b>--linked</b>. Open every source you use.</p></details>`
  if($('#third-source'))$('#third-source').onclick=()=>{
    const lookup=data.triads.rows.find(t=>rows.some(r=>t.link===r.receipt))
    originState.title=String(rule.app)
    originState.status='all'
    originState.cell=lookup.cell
    location.hash='#provenance'
  }
  bind('group',key=>{
    cases.focus=key
    const y=menu.scrollTop
    showCase()
    menu.scrollTop=y;focusControl('#case-menu [aria-pressed=true]')
    if(innerWidth<802)detail.scrollIntoView({block:'start'})
    else if(detail.getBoundingClientRect().top<0)detail.scrollIntoView({block:'start'})
  })
  const button=$('[aria-pressed=true]',menu)
  if(button)menu.scrollTop=button.offsetTop-menu.offsetTop-14
}
function casebook(){
  root.innerHTML=head('Rule & player evidence','One rule, different experiences',
    'Explore 140 reviewed links in 62 games. Searching a rule also brings back the other accounts attached to it. Seven examples show how an agent might turn a disagreement into a test.')+
    `<div class="row">${more('reviews','See what the summaries missed','quiet')}</div>
    <div class="filters case-filters">
      <label class="search">Find <input type="search" id="case-query" placeholder="Title, operation or keyword" value="${esc(cases.query)}"></label>
      <label class="search">Genre<select id="case-genre"><option value="">All six</option>
        ${Object.entries(topics).map(([k,v])=>`<option value="${k}" ${k===cases.genre?'selected':''}>${esc(v)}</option>`).join('')}</select></label>
      <label class="check"><input type="checkbox" id="featured" ${cases.featured?'checked':''}> Test examples only</label>
    </div>
    <div class="layout refs case-layout">
     <aside class="sheet"><div class="eyebrow" id="case-count" aria-live="polite"></div><div id="case-menu" class="menu"></div></aside>
     <article class="sheet" id="case-detail" aria-live="polite"></article>
    </div>
    <article class="sheet"><div class="topline"><h3>How a link gets in</h3>${more('audit','Inspect the counts','quiet')}</div>
      <p>One AI reader examined all 4,091 possible pairings in 181 games. Two readings agreed on 184 pairs with a specific experience. Checking the underlying passages left 160. A final review removed 20 more with weak or unclear overlap. The remaining 140 pairings use 80 rules and 135 player records. This process cannot measure how many matches were missed.</p>
      <p class="caption">The casebook uses public paraphrases, including English Wikipedia adaptations under <a target="_blank" rel="noreferrer noopener" href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a>. Each rule has its own attribution and revision. No raw Steam reviews or individual review URLs are included.</p></article>`
  $('#case-query').oninput=e=>{cases.query=e.target.value;showCase()}
  $('#case-genre').onchange=e=>{cases.genre=e.target.value;showCase()}
  $('#featured').onchange=e=>{cases.featured=e.target.checked;showCase()}
  showCase()
}
