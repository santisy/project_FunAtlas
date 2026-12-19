const lab={index:0,hours:24,revised:false}
const caseNames=['Offline cap','Missed note','Kitchen queue','Card ownership']
const sampleNames=['Hours away','First miss','Two customers','Workbench setup']
const fields=['Applause','Streak','Orders served','New pieces']
function plotHour(r){
  const x=h=>24+398*h/32, y=n=>132-n*2.23
  const history=r.original.observations
  const paid=history[lab.hours].candidate.earned.value
  const orig=history[lab.hours].baseline.earned.value
  const active=lab.revised?orig:paid
  return `<svg class="plot" viewBox="0 0 446 164" role="img" aria-label="Applause accrues at four per hour up to hour eight. The draft keeps paying at one per hour through hour 24.">
    <path d="M24 132H422M24 ${y(32)}H422M24 ${y(48)}H422" stroke="#dedfe8" stroke-dasharray="4 5"/>
    <path d="M${x(8)} 15V132" stroke="#8a91a6" stroke-dasharray="4 4"/>
    <path d="M${x(8)} ${y(32)} L${x(24)} ${y(48)}H422V${y(32)}Z" fill="#ffab84" opacity="${lab.revised?.16:.44}"/>
    <polyline points="${history.map((s,i)=>x(i)+','+y(s.candidate.earned.value)).join(' ')}" fill="none" stroke="#cc4921" stroke-width="3.5" stroke-linejoin="round" opacity="${lab.revised?.4:1}"/>
    <polyline points="${history.map((s,i)=>x(i)+','+y(s.baseline.earned.value)).join(' ')}" fill="none" stroke="#5444db" stroke-width="3.5" stroke-linejoin="round"/>
    <g font-size="11.5" fill="#465068"><text x="2" y="${y(48)+4}">48</text><text x="2" y="${y(32)+4}">32</text>
      <text x="3" y="136">0</text>${[0,8,16,24,32].map(h=>`<text x="${x(h)}" y="152" text-anchor="middle">${h}h</text>`).join('')}</g>
    <path d="M${x(lab.hours)} 13V132" stroke="#222639" stroke-dasharray="3 3"/>
    <circle cx="${x(lab.hours)}" cy="${y(active)}" r="6.5" stroke="white" stroke-width="2.5" fill="${!lab.revised&&paid>orig?'#bd3b16':'#4937d3'}"/>
  </svg>`
}
function paintTest(){
  const row=data.examples[lab.index]
  const revised=lab.revised
  const sample=[lab.hours,0,1,0][lab.index]
  const test=row[revised?'revision':'original']
  const obs=test.observations[sample], rule=test.rules[0]
  const field=rule.expect.field, base=obs.baseline[field].value, now=obs.candidate[field]?.value
  const unknown=now===undefined, outside=lab.index===0&&lab.hours<8
  const fault=!unknown&&now>base
  const verdict=unknown?'Needs clarification':outside?'Before the cap':fault?'Counterexample':'Within this sample'
  const reason=unknown?'A printed mark and a loose token have different costs. Ask which one the maker meant.':
    outside?'The hard stop has not triggered yet. Move the slider past eight hours.':
    fault?['The first extra point appears at hour nine.','The streak survived a miss.','The cook completed a second order.'][lab.index]:
    'The submitted value meets this condition. Other rules may still fail.'
  $('#test-readout').innerHTML=`<div class="readings">${item('Baseline',base)}${item(revised?'Revision':'Draft',unknown?'?':now)}${item('Difference',unknown?'?':signed(now-base))}</div>
    <div class="note ${fault?'warning':''} ${unknown||outside?'open':''}"><b>${verdict}</b><p>${reason}</p></div>`
  if (!lab.index){
    $('#hours').textContent=lab.hours+' h'
    $('#chart').innerHTML=plotHour(row)
  }
}
function rules(){
  const i=lab.index, r=data.examples[i], rec=r.record
  const orig=r.original
  const tested=r[lab.revised?'revision':'original']
  const sample=tested.result.rules[0]
  root.innerHTML=head('01 / Rule checks','Where a good analogy breaks',
    'Four proposals drew repeated rule objections in the paired comparison. We translated them into small, explicit tests afterwards. These examples do not measure automatic error detection.')+
  pills(caseNames,i,'case')+
  `<div class="duo lab">
    <div class="stack">
      <article class="sheet">
      <div class="topline"><span class="eyebrow">Original maker brief</span><span class="code">${esc(r.id)}</span></div>
      <p class="body">${esc(r.question)}</p>
      <div class="ruleline"><span>Rule under test</span><b>${esc(orig.rules[0].text)}</b></div>
      </article>
      <article class="sheet">
        <div class="topline"><span class="eyebrow">${roles[rec.role]}</span><span class="code">${esc(rec.date)}</span></div>
        <h3>${esc(rec.game)}</h3>
        <p>${esc(rec.statement)}</p><p class="caption">${esc(rec.limitation)}</p>
        <div class="note open"><b>Where the analogy ends</b><p>${esc(r.difference)}</p></div>
        ${provenance(rec)}
      </article>
      <details class="sheet"><summary>Compare the original actions</summary>
        <h4>With the selected source</h4><p>${esc(r.proposal)}</p>
        <h4>Without a source</h4><p>${esc(r.unaided)}</p>
        <p class="caption">These are the complete action fields. The judge also saw reasoning and test plans. Whether a proposal received two rule flags could depend on its opponent.</p>
      </details>
    </div>
    <article class="sheet test">
      <span class="eyebrow">${i+1} of 4 &nbsp; / &nbsp; ${esc(r.title)}</span>
      <div class="switches">${pills({'0':'Model draft','1':'Worked revision'},lab.revised?1:0,'revision')}</div>
      <p class="body">${esc(lab.revised?r.repair:r.proposal)}</p>
      <p class="caption">${esc(r.assumption)}</p>
      <div class="topline measure"><b>${fields[i]}</b><span>${sampleNames[i]} ${i?'':'<output id="hours" for="away"></output>'}</span></div>
      ${i?'':`<div id="chart"></div>
        <div class="legend"><span><i class="wins"></i>Hard cap</span><span><i class="losses"></i>Draft</span></div>
        <input id="away" aria-label="Hours away" type="range" min="0" max="32" step="1" value="${lab.hours}">
        <div class="ticks">${[0,8,9,24,32].map(v=>`<button data-hour="${v}">${v} h</button>`).join('')}</div>`}
      <div id="test-readout" aria-live="polite"></div>
      <p class="caption">Across ${tested.observations.length} supplied observations, ${sample.triggered} triggered the rule. Full check · ${esc(label(tested.result.status))}.</p>
      <h4>What to measure next</h4><p>${esc(r.test)}</p>
      <p class="caption">${esc(r.unknown)}</p>
      ${raw({rules:tested.rules, result:tested.result},'Inspect the formal check')}
    </article>
  </div>
  <div class="row bottom">${more('log','See an objection in the MCP log','quiet')}${more('flight','Explore measured play','quiet')}</div>`
  paintTest()
  bind('case',v=>{lab.index=Number(v);lab.revised=false;rules();focusControl('[data-case="'+v+'"]')})
  bind('revision',v=>{lab.revised=v==='1';rules();focusControl('[data-revision="'+v+'"]')})
  if(!i){
    $('#away').oninput=e=>{lab.hours=Number(e.target.value);paintTest()}
    bind('hour',v=>{lab.hours=Number(v);$('#away').value=v;paintTest()})
  }
}
