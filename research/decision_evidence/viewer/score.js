const audit={method:'unaided',page:'all',question:'b12-idle'}
const outcomesText={win:'Win',loss:'Loss',disagreement:'Order disagreement',identical:'Identical answer',tie:'Stable tie',missing:'Missing'}
const componentNames={R:'Retrieval at 8',N:'Update relevance',C:'Three claims per title',A:'New-title replication',B:'Avoid false conflicts',F:'Query expansion'}
const fmtP=n=>n<.001?'<0.001':n.toFixed(3)
function testRows(){
  const rows=[...['R','N','C'].map(k=>[k,report.components.tests[k]]),...['A','B','F'].map(k=>[k,report.followup.tests[k]])]
  return rows.map(([key,r])=>`<tr><th scope="row">${componentNames[key]}</th><td>${r.n}</td><td>${r.previous} → ${r.candidate}</td><td>${pp(r.net)}</td>
  <td>${ci(r.interval)}</td><td>${esc(fmtP(r.corrected))}</td><td>${r.passes?'Initial pass':'No'}</td></tr>`).join('')
}
function outcomeRows(){
  const sources=report.context.comparison.primary.arms
  return [['Added context vs. original note',sources.original],['Added context vs. extra control',sources.control],['Added context vs. unaided',sources.unaided],
    ['Selected note vs. unaided',report.decisions.arms.unaided],['Selected note vs. first hit',report.decisions.arms.first]].map(([s,r])=>`<tr>
    <th scope="row">${s}</th><td>${r.wins}</td><td>${r.losses}</td><td>${r.unresolved}</td><td>${pp(r.net)}</td>
    <td>${ci(r.by_author)}</td><td>${r.rules} / ${r.comparator_rules}</td></tr>`).join('')
}
function auditRecord(){
  const key=audit.question, arm=audit.method, r=data.cases[key], m=data.matches[key].routes.review_literal
  const v=r[arm], a=data.votes[key][arm]
  const name={selected:'Selected',unaided:'Unaided',first:'First hit',tie:'Tie'}
  const votes=a.length===2&&a.every(x=>x)?a.map((ballot,i)=>`<div class="vote"><b>Vote ${i+1}</b><span>A · ${name[ballot.order[0]]}</span><span>B · ${name[ballot.order[1]]}</span><strong>${name[ballot.choice]}</strong></div>`).join(''):
    `<p>${a.length?'No second model response was needed for identical visible answers.':'No complete discussion pair was available.'}</p>`
  const reason={win:'The selected proposal won in both orders.',loss:'The comparison proposal won in both orders.',
    disagreement:'The judgments changed when presentation order changed.',tie:'Neither proposal won in both orders. The pair ended in a stable tie.',
    identical:'The same action, explanation and test were used.',missing:r.intact?'No answer was received for one request. It was never retried.':'The original authoring slot was unusable. It remains in the denominator.'}
  $('#pair-detail').innerHTML=`<div class="topline"><span class="code">${esc(key)}</span><span class="tag">${outcomesText[v.outcome]}</span></div>
    <h3>${esc(label(r.genre))} · ${esc(r.batch)}</h3><p>${reason[v.outcome]}</p>
    ${votes}
    <h4>Evidence selected</h4><p>${m.key?`${roles[m.role]} · ${m.grade==='DD'?'Direct in both orientations':'Directness unconfirmed'}<code>${esc(m.key)}</code>`:
    (r.intact?'The reader declined the pool. The maker used its unaided answer.':'No source was assigned.')}</p>
    ${v.issue||v.other_issue?`<p class="note warning">Repeated rule objection · ${v.issue?'Selected proposal':'Comparison proposal'}</p>`:''}
    ${raw({pair:r,ballots:a,source:m},'Inspect coded ballots and lengths')}`
}
function pairMenu(){
  const entries=Object.entries(data.cases).filter(([,v])=>audit.page==='all'||v[audit.method].outcome===audit.page)
  if(!entries.some(([k])=>k===audit.question))audit.question=entries[0]?.[0]
  $('#pair-menu').innerHTML=entries.map(([key,r])=>`<button data-pair="${esc(key)}" aria-pressed="${audit.question===key}"><b>${esc(key)}</b>
   <span>${outcomesText[r[audit.method].outcome]}</span></button>`).join('')
  $('#pair-count').textContent=entries.length+' / 216 pairs'
  const menu=$('#pair-menu'),current=$('[aria-pressed=true]',menu)
  if(current)menu.scrollTop=current.offsetTop-menu.offsetTop-menu.clientHeight*.3
  bind('pair',(key,el)=>{
    audit.question=key
    all('[data-pair]').forEach(b=>b.setAttribute('aria-pressed',String(b===el)))
    auditRecord()
  })
  if(entries.length)auditRecord()
}
function score(){
  const r=report.decisions.arms[audit.method], totals=data.usage.totals, scale=data.usage.unit_denominator
  const fees=Object.entries(data.usage.stages).sort((a,b)=>b[1].receipt_off_peak-a[1].receipt_off_peak)
  const countCases=r.counts
  const slots=Object.fromEntries(Object.entries({all:'All outcomes',...outcomesText}).filter(([k])=>k==='all'||countCases[k]))
  const selectOptions=Object.entries(slots).map(([k,s])=>`<option value="${k}" ${audit.page===k?'selected':''}>${s} (${countCases[k]||216})</option>`).join('')
  root.innerHTML=head('05 / Evidence audit','Which results held up?',
    'The same 216 assigned briefs appear in both decision studies. Each pair uses reversed order. Only a consistent preference counts as a win. The net percentages use all slots, including missing ones.')+
    `<section class="sheet">
    <h2>Decision quality</h2><p>One model deployment wrote, answered and judged the briefs in separate calls. No comparison passed all gates. A second AI reader checked a masked sample.</p>
    <div class="tablebox" tabindex="0"><table><thead><tr><th>Compared routes</th><th>Won</th><th>Lost</th><th>Open</th><th>Net</th><th>95% interval by batch</th><th>Flags</th></tr></thead><tbody>${outcomeRows()}</tbody></table></div>
    <p class="caption">Flags show repeated hard-rule objections to the first and second proposals. Open includes ties, order disagreements, identical answers and missing comparisons. pp means percentage points. “Unaided” uses the same maker with no report.</p>
    </section>
    <section class="sheet"><h2>Component tests</h2>
      <div class="tablebox" tabindex="0"><table><thead><tr><th>Endpoint</th><th>Slots</th><th>Correct</th><th>Change</th><th>95% interval</th><th>Adjusted p</th><th>Gate</th></tr></thead><tbody>${testRows()}</tbody></table></div>
      <p class="caption">Two families of three comparisons. Each family uses Holm correction, a minimum gain of ten percentage points and a positive lower interval end. Verification tests also check harmful errors. The initial three-claim gain shrank on new titles. Retrieval here has a known target, unlike the open design briefs.</p>
      <details class="raw"><summary>What exactly changed?</summary>
      <p>Retrieval compares the original BM25 and E5 fusion with a second, interaction-oriented representation. Update relevance compares its first hit with a reader of 12. Claim verification compares direct reading with an explicit scope check. Replication uses 120 new games. The conflict test asks whether two statements can coexist. Query expansion adds two search phrases to a mixed-source search.</p>
      <p>The 14 to 49 change on the opening page compares the mixed-source first hit with rereading up to 16. That comparison is exploratory. Expanding the query after rereading moved from 49 to 52 and did not pass the gate.</p></details>
    </section>
    ${linkStudy()}
    <div id="pair-title" class="sectionline"><h2>Read the ballots</h2>
     ${pills({unaided:'Against unaided',first:'Against first hit'},audit.method,'versus')}</div>
    <div class="layout refs"><aside class="sheet">
     <label class="search">Show<select id="pair-filter">${selectOptions}</select></label>
     <p class="caption" id="pair-count"></p><div class="menu pairs" id="pair-menu"></div>
    </aside><article class="sheet" id="pair-detail" aria-live="polite"></article></div>
    <article class="sheet">
      <h2>Usage and provenance</h2>
      <div class="readings">${item('Replies',count(totals.receipts))}${item('Unconfirmed',totals.pending)}${item('Estimate','¥'+(totals.receipt_off_peak/scale).toFixed(2))}</div>
      <p>The local study recorded ${count(totals.prompt)} input tokens, including ${count(totals.cached)} cache hits, and ${count(totals.completion)} output tokens. The estimate uses <a href="https://api-docs.deepseek.com/zh-cn/quick_start/pricing" rel="noreferrer noopener" target="_blank">DeepSeek’s off-peak rates</a>. It excludes ¥${totals.pending_ceiling/scale} reserved for the dropped connection. This estimate is separate from the provider invoice.</p>
      <details class="raw"><summary>21 stages · receipts and tokens</summary>
      <div class="tablebox" tabindex="0"><table><thead><tr><th>Stage</th><th>Replies</th><th>Input</th><th>Output</th><th>Median ms</th><th>CNY</th></tr></thead>
      <tbody>${fees.map(([k,s])=>`<tr><th>${esc(k)}</th><td>${count(s.receipts)}</td><td>${count(s.prompt)}</td><td>${count(s.completion)}</td><td>${Math.round(s.median_ms)}</td><td>${(s.receipt_off_peak/scale).toFixed(4)}</td></tr>`).join('')}</tbody></table></div></details>
      <p class="caption">The study transmitted screened passages from public developer updates. An earlier filter let a public nickname in an acknowledgment through in two DeepSeek requests. It is excluded here. A stricter filter now blocks such credits before a new send. No raw player review was included in these extraction requests. A separate Codex audit read screened player excerpts.</p>
    </article>`
  pairMenu()
  $('#pair-filter').onchange=e=>{audit.page=e.target.value;pairMenu()}
  bind('versus',v=>{
    const y=$('#pair-title').getBoundingClientRect().top
    audit.method=v;audit.page='all';score()
    scrollBy(0,$('#pair-title').getBoundingClientRect().top-y)
    focusControl('[data-versus="'+v+'"]')
  })
}
function linkStudy(){
  const {choices,all,contrasts}=data.links.strict
  const terms={fixed:'Fixed random order',bm25:'BM25',query:'E5 query',hybrid:'BM25 and E5',passage:'E5 passage similarity'}
  const main=data.contribution.panel
  const smaller=data.contribution.stricter
  return `<section class="sheet">
     <div class="topline"><h2>Can the source’s contribution be identified?</h2><span class="tag">Exploratory</span></div>
     <p>One masked reader examined ${main.n} cases after the main analysis. For each, the reader saw two answers and two sources in shuffled order. An identifiable new operation or test from the supplied source appeared in ${main.cells.given_selected} assisted answers and ${main.cells.given_unaided} unaided answers. A different, unused source matched ${main.cells.alternative_selected} and ${main.cells.alternative_unaided}.</p>
     <div class="tablebox" tabindex="0"><table><thead><tr><th>Panel</th><th>Cases</th><th>Gain</th><th>Loss</th><th>No direction</th><th>Net</th><th>95% interval</th></tr></thead>
     <tbody>${[[main,'Masked reading'],[smaller,'Less prior exposure']].map(([s,k])=>`<tr><th>${k}</th><td>${s.n}</td><td>${s.gains}</td><td>${s.losses}</td><td>${s.neutral}</td><td>${pp(s.net)}</td><td>${ci(s.interval)}</td></tr>`).join('')}</tbody></table></div>
     <p class="caption">Net subtracts the unused-source margin from the supplied-source margin. After excluding more cases with possible prior exposure, the interval spans zero. Only seven of the 43 pairs changed the primary intervention. A visible influence on a decision says little about its quality.</p>
   </section>
   <section class="sheet"><div class="topline"><h2>Can a rule find a player account?</h2>${more('cases','Open casebook','quiet')}</div>
     <p>Using each rule as a query in its own game, two readings agreed on a relevant experience for ${all.with_match} of ${all.rules} rules. ${choices.rules} rules had at least two candidates. ${choices.rules-choices.with_match} of those had no agreed match. All methods faced the same candidate sets before any reading.</p>
     <div class="tablebox" tabindex="0"><table><thead><tr><th>Method</th><th>First hit</th><th>Top three</th><th>No return</th><th>First vs. BM25</th><th>95% interval</th><th>Adjusted p</th></tr></thead>
       <tbody>${Object.entries(terms).map(([m,n])=>{
         const s=choices.methods[m],c=contrasts[m]
         return `<tr><th>${n}</th><td>${s.hits}</td><td>${s.top3}</td><td>${s.abstain}</td><td>${c?pp(c.net):'—'}</td><td>${c?ci(c.interval):'—'}</td><td>${c?fmtP(c.adjusted):'—'}</td></tr>`
       }).join('')}</tbody>
     </table></div>
     <p class="caption">The table uses all 336 rules with multiple options. Random order would give about ${choices.expected['1'].toFixed(2)} first hits on average. Rankings were frozen before two readings by one AI. Links passing later editorial checks are a separate, smaller collection. This test does not represent a new design question.</p>
   </section>`
}
