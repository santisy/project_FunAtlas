// Retrospective source diagnostic. These six stories never alter the maker's index.
const reviewState={slot:25,group:'gap',level:'part_or_focus'}
const reviewArms={first:'First excerpt only',second_core:'Next review’s excerpt',random:'Random in first review',
  sibling:'Search first review',lexical:'Search all · BM25',dense:'Search all · E5',wide:'Search all · fusion'}
const reviewLevels={primary:'Two readings',part_or_focus:'Checked overlap',focus:'Core condition'}
const reviewGroups={gap:'150 earlier gaps',reference:'72 with earlier matches'}
function reviewChart(){
  const {group,level}=reviewState
  const {summary,comparisons,have_two}=data.reviewResults[group]
  const result=level==='primary'?summary:data.reviewScope[group][level]
  const hits=arm=>result.methods[arm][arm==='first'?'alone':'at_two']
  const pair=comparisons.budget
  const check=group==='gap'
  const text={
    primary:'Both readings found a specific player response to at least one stated interaction. The rule passage was checked only afterwards.',
    part_or_focus:'The wiki excerpt supports the rule and the review has a distinct, traceable observation about at least one named part. Other conditions may remain unanswered.',
    focus:'Also require an observation about the central interaction and its defining condition. There may still be unrelated parts of a rule. This test is retrospective.'
  }
  $('#review-series').innerHTML=`<div class="topline"><h2>One extra read</h2>${pills(reviewGroups,group,'pool')}</div>
    ${pills(reviewLevels,level,'strength')}<p class="caption">${text[level]}</p>
    <div class="review-bars">${Object.entries(reviewArms).map(([key,label])=>
      `<div class="review-bar" data-arm="${key}"><span>${label}</span>
      <div><i style="width:${100*hits(key)/summary.assigned}%"></i></div>
      <b>${hits(key)} / ${summary.assigned}</b></div>`).join('')}</div>
    <p class="caption">Each line adds at most one passage to the same first excerpt. A rule counts once if either qualifies. All ${summary.assigned} assigned games count, including ${summary.assigned-summary.eligible} without eligible text. “All” means eligible alternatives in that game.</p>
    <aside class="note ${check?'':'warning'}"><b>${check?'Most gaps remain open.':'The pattern changes when the summaries already matched.'}</b>
      <p>${check?'Compared with another original excerpt, searching the other passages by fusion covers more of these games. BM25 alone is competitive.':'In this separate group, reading another original excerpt covers more of these games than fusion over the other passages.'} The group was defined using earlier judgments unavailable to a live system.</p></aside>
    <details class="raw"><summary>Paired comparison before the extra source check</summary>
      <p>Fusion versus another original excerpt, using only the two readings. ${pair.gained} gains, ${pair.lost} losses, ${pair.same} unchanged. ${pp(pair.delta)}, 95% title interval ${ci(pair.interval)}. ${check?'Holm-adjusted sign p = '+pair.adjusted.toFixed(3)+'.':''}</p>
      <p>Only ${have_two.n} games offered a second review. Restricting both methods to those games gives ${have_two.gained} gains and ${have_two.lost} losses. The two-sided sign p is ${have_two.p.toFixed(3)} before correction.</p>
      ${raw(data.reviewResults[group],'Rankings and language counts')}</details>`
  for(const [name,field] of [['pool','group'],['strength','level']]){
    bind(name,key=>{
      reviewState[field]=key
      reviewChart()
      focusControl('[data-'+name+'="'+key+'"]')
    })
  }
}
function showReview(){
  const {reading:r,rule,player,receipt}=data.reviewExamples.find(c=>c.reading.slot===reviewState.slot)
  const origin=r.detail==='N'?'Elsewhere in this review':r.detail==='L'?'In the cited excerpt':'Already in the summary'
  $('#review-origin').innerHTML=`<div class="topline"><span class="tag">${origin}</span>
    <span class="code">Reading ${r.slot} · ${r.scope==='F'?'Core condition':'Part of the rule'}</span></div>
    <h2>${esc(r.question)}</h2>
    <div class="trio">
      <section class="sheet document-rule"><span class="micro">01 / Rule</span>
        <h3>${esc(rule.game)}</h3><p>${esc(rule.statement)}</p>
        <details class="inline-evidence"><summary>Wiki source &amp; credit</summary>${provenance(rule)}</details></section>
      <section class="sheet document-player"><span class="micro">02 / Published summary</span>
        <h3>${esc(player.date)}</h3><p>${esc(player.statement)}</p>
        <details class="inline-evidence"><summary>Cited passage receipt</summary><p class="caption">${esc(player.limitation)}</p>${provenance(player)}</details></section>
      <section class="sheet document-developer"><span class="micro">03 / New reading</span>
        <h3>${origin}</h3><p>${esc(r.observation)}</p>
        <details class="inline-evidence"><summary>Location &amp; audit mark</summary>
          <p>Review span, UTF-8 bytes ${count(r.span.start)}–${count(r.span.end)} (exclusive end). This paraphrase is for the audit only.</p>
          ${raw({reading:r,receipt},'Byte locations and receipt')}</details></section>
    </div><div class="duo review-actions">
    <aside class="note"><b>What a maker could test</b><p>${esc(r.check)}</p></aside>
    <aside class="note open"><b>What remains open</b><p>${esc(r.limit)}</p></aside></div>`
}
function reviews(){
  root.innerHTML=head('Casebook &nbsp; / &nbsp; Review audit','What did the summary miss?',
    'One player can describe several decisions in a single review. Follow the same document from a published summary back to another observation. Each proposed test is a hypothesis for a new game.')+
    `<div class="filters review-choices"><label class="search">Example<select id="review-story">
      ${data.reviewExamples.map(c=>`<option value="${c.reading.slot}">${esc(c.player.game)}</option>`).join('')}
    </select></label><button id="cycle-story" class="subtle">Next example ${arrow}</button>${more('cases','Back to casebook','quiet')}</div>
    <article id="review-origin" aria-live="polite"></article>
    <p class="caption">Four examples cover all additional passages in the wide search that survived the core check for gap games. The other two illustrate an omission and a possible reading error. No new statements entered the casebook.</p>
    <div class="sectionlabel"><span>Change the evidence standard</span><span>One known rule per game in each group</span></div>
    <div class="layout review-research">
      <article class="sheet" id="review-series" aria-live="polite"></article>
      <article class="sheet"><span class="eyebrow">Why the counts shrink</span>
        <h2>Follow the 150 gaps</h2>
        <p>None had a repeated rule-to-response match in the earlier summaries. The two groups overlap by game, so their totals stay separate.</p>
        ${item('Earlier gaps with eligible text', '137 / 150')}
        ${item('Original excerpt matched twice', '19')}
        ${item('Also search other passages', '35')}
        ${item('After checking source and detail', '28')}
        ${item('Require the core condition too', '5')}
        <p>Of the 19 initial matches, 12 already had a relevant detail in the summary. Six had a detail the summary omitted. One was too weak.</p>
        <p>Searching across reviews added 16 initial matches. Ten additions survived the extra check. One of those addressed the core condition. Three other passages on a core condition concerned already matched rules.</p>
        <p class="caption">One Codex reader read 1,046 pairs, then 334 in isolation with prior choices and search methods hidden. The extra check followed the results. No independent human review.</p>
        <details class="raw"><summary>What was searched?</summary>
        <p>1,171 archived reviews supplied one cited passage each and 14,497 other passages. Each alternative is disjoint from the cited bytes. Alternatives can overlap one another. Search used English rule summaries and untranslated passages. BM25 is lexical search. E5 compares vectors. Fusion adds reciprocal ranks.</p>
        <p>Among 1,663 archived reviews, 156 failed the additional screen on the original passage and 336 had no eligible alternative. The screen can reject useful terms. Search misses cannot identify discarded reviews.</p>
        ${raw(data.reviewScope,'Both scope checks')}</details>
      </article>
    </div>`
  const control=$('#review-story')
  control.value=String(reviewState.slot)
  control.onchange=()=>{reviewState.slot=Number(control.value);showReview()}
  $('#cycle-story').onclick=()=>{control.selectedIndex=(control.selectedIndex+1)%control.options.length;control.onchange()}
  showReview()
  reviewChart()
}
