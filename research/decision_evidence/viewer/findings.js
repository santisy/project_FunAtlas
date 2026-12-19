function skyIllustration(distance) {
  const x=Math.min(414,65+distance/22*349)
  return `<svg viewBox="0 0 540 160" aria-hidden="true" class="skyart" fill="none">
    <g fill="#fff" fill-opacity=".74">
      <path d="M7 47a13 13 0 0 1 13-15A25 25 0 0 1 68 28a16 16 0 0 1 23 12 9 9 0 0 1 12 7Z"/>
      <path d="M339 41q4-10 14-9a19 19 0 0 1 36 2q14 0 15 7zM485 26a9 9 0 0 1 11-8 15 15 0 0 1 28 3q14 0 16 5z"/>
      <path d="M0 147q28-21 51-6 20-10 38 1 24-21 52-3 19-17 41 0 28-10 46 2 18-13 29 3 42-26 82-2 20-11 39 4 44-21 58 0 35-30 66-5 20-15 43 1v19H0Z"/>
    </g>
    <g stroke="#19213e" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round">
      <path d="M28 111c0-44 63-51 86-28 20 21-6 33-19 21-18-15 14-52 60-40 43 12 67 43 111 36s60-54 103-43c28 7 36 40 74 30" stroke-dasharray="3 8" opacity=".7"/>
      <g transform="translate(453 0)">
        <path fill="#c0946a" d="M14 70h9v70h-9z"/><path fill="#ed6443" d="M-9 60a17 17 0 0 1 17-17h34a17 17 0 0 1 17 17v26H-9z"/>
        <path fill="#fff1da" d="M-9 60a17 17 0 0 1 34 0v26H-9z"/>
        <path d="M-2 62h19M42 63V27h19v11H42" fill="#ffbd39"/>
        <path d="M-25 139q14-10 21-5 14-14 30-4 23-6 36 9" stroke="#3b8eaf"/>
      </g>
      <g transform="translate(${x} 81) rotate(-12)">
        <path d="M-53-11 51-25-13 13z" fill="#fffdf6"/><path d="M-13 13 51-25-2 32z" fill="#7280ff"/>
        <path d="M-2 32 12 15 51-25z" fill="#5147c8"/>
        <path d="M-7 7 51-25 26 33z" fill="#fff8e7"/><path d="m-42-7 7 6m2-7 7 6m43 21 12-15m-6 21 9-11" stroke="#ef6335" stroke-width="4"/>
        <rect x="-16" y="-24" width="33" height="23" rx="3" fill="#ffc049"/><path d="m-15-21 16 12 15-12"/>
      </g>
      <path d="M161 25v13m-6-7h12m198 76v12m-6-6h12M59 95v11m-5-5h10" stroke-width="2"/>
    </g></svg>`
}

function findings(){
  const scores=report.decisions.arms.unaided
  const branches=data.paths['5']
  const p=branches.first_unique
  const state=data.sky['5'][p]
  const discovery=report.followup.discovery.all
  root.innerHTML=`<section class="hero">
    <div class="opening">
    <span class="eyebrow"><span class="signal"></span>Engine study &nbsp; / &nbsp; 17 Dec 2026</span>
    <h1>Better matches.<br><em>Better decisions?</em></h1>
    <p>Reading up to 16 candidates raised directly relevant matches from <b>${discovery.literal.direct} to ${discovery.review_literal.direct}</b> across 216 design briefs. We still couldn’t show a reliable gain in the advice itself.</p>
    <div class="row">${more('cases','Browse the casebook')}${more('farm','Try a design test','quiet')}</div>
    <div class="ask-link row">${more('clarify','Try a follow-up question','quiet')}${more('reviews','Trace a review','quiet')}</div>
    </div>
    <div class="postcard">
      <div class="stamp"><span class="micro">Sky Post &nbsp; / &nbsp; Recorded run</span><span class="tag">2 flights left</span></div>
      ${skyIllustration(state.distance)}
      <div class="mailer">
      <h2>Can you deliver the mail?</h2>
      <p>You need <b>${22-state.distance} km</b> with <b>${state.fuel} fuel</b>. Choose your next flight.</p>
      <div class="hand compact">${buttons('5',p,false,true)}</div>
      <div class="receiptline"><span>${state.distance} / 22 km</span><span>${more('flight','Inspect routes','quiet')}</span></div>
      </div>
    </div>
  </section>
  <div class="sectionlabel"><span>The same 216 briefs</span><span>Six genres &nbsp; · &nbsp; 36 writing batches</span></div>
  <div class="duo results">
    <article class="sheet">
      <span class="eyebrow">01 &nbsp; / &nbsp; Selection</span>
      <h2>Was there a useful precedent?</h2>
      <p>A direct match shares an interaction and a constraint. These judgments concern relevance alone.</p>
      <div class="bars">${[['First hit',discovery.literal.direct],['Reread shortlist',discovery.review_literal.direct]].map(([label,n],i)=>`<div class="barrow"><span>${label}</span><div><i class="${i?'grown':''}" style="width:${100*n/216}%"></i></div><b>${n} / 216</b></div>`).join('')}</div>
      <p class="caption">The second reader found the same direction on a separate reading of 70 of these briefs. The readers disagreed on many individual cases.</p>
    </article>
    <article class="sheet">
      <span class="eyebrow">02 &nbsp; / &nbsp; Recommendation</span>
      <h2>Did it change the advice for the better?</h2>
      <p>Against the same maker without a reference, the selected route won ${scores.wins} comparisons and lost ${scores.losses}.</p>
      ${outcomes(scores)}
      <p class="caption">Net ${pp(scores.net)}. The 95% interval by writing batch runs from ${ci(scores.by_author)}. Order changes and unchanged answers both count as unresolved.</p>
    </article>
  </div>
  ${filterPanel()}
  <section class="sheet">
    <div class="topline"><h2>Two good options, or just two buttons?</h2>
      ${more('outcomes','Compare two harvests','quiet')}</div>
    <p>A farm keeps both plans available after automation. Test whether either one changes the harvest. On a recorded flight, see why two moves with identical winning distances can lead to different failures.</p>
    ${more('tradeoffs','Inspect a flight decision','quiet')}
  </section>
  <section class="sheet">
    <div class="topline"><h2>Start with a single loss.</h2>
      ${more('probes','Follow the next replay','quiet')}</div>
    <p>See the original request, the buttons the server asked to try and what remained unknown after 32 rounds. The same game can require different edits depending on the maker’s goal.</p>
    <div class="topline">${more('memory','See what a later run can reuse','quiet')}
      ${more('proof','Check the same advice after a rule change','quiet')}</div>
  </section>
  <article class="band"><div><span class="eyebrow">What an agent can check today</span>
    <h2>One project. Two kinds of evidence.</h2>
    <p>A source can tell you what another game did. A replay can show what the current build permits. See how the local agent interface separates them and suspends a proposal when its source is challenged.</p>
    </div>${more('log','Inspect the MCP log','action light')}</article>
  <p class="caption">This research profile uses the frozen v0.5 library. Model judgments are fallible, and the game sessions here were automated. No human preference or improvement in enjoyment has been measured.</p>`
  setupFilter()
  $('a[href="#tradeoffs"]').onclick=showRisk
  $('.receiptline a').onclick=()=>{flight.mode='5';flight.prefix=p;flight.show=false}
  bind('first', key=>{flight.mode='5';flight.prefix=p+key;flight.show=false;location.hash='#flight'})
}
