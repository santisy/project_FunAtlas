const routes={findings:['Findings',findings], cases:['Casebook',casebook], farm:['Farm test',farmTest],
  rules:['Rules',rules], flight:['Replay',play],timing:['Loss report',timingReport], sources:['Updates',library], log:['MCP log',logs], audit:['Audit',score]}
const related={
  proof:['timing','Check a claim',showProof],
  memory:['timing','Replay history',showSeries],
  probes:['timing','Limited replays',showExperiment],
  clarify:['flight','One more question',clarify],
  provenance:['sources','Source checks',sourceChecks],
  reviews:['cases','Review audit',reviews],
  outcomes:['farm','Two harvests',gardenPlans],
  tradeoffs:['flight','Choice outcomes',compareFlights]
}
function navigate(){
  const requested=location.hash.slice(1)
  const nested=Object.hasOwn(related,requested)?related[requested]:null
  const key=nested?nested[0]:Object.hasOwn(routes,requested)?requested:'findings'
  const [title,display]=nested?nested.slice(1):routes[key]
  $('#nav').innerHTML=Object.entries(routes).map(([id,[label]])=>
    `<a href="#${id}" ${key===id?'aria-current="page"':''}>${label}</a>`).join('')
  document.title=title+' · FunAtlas Decision Lab'
  display()
  scrollTo({top:0,behavior:'instant'})
  if(innerWidth<760)$('#nav [aria-current]').scrollIntoView({block:'nearest',inline:'center'})
  if(location.hash)root.focus({preventScroll:true})
}
$('.skip').onclick=e=>{
  e.preventDefault()
  root.focus({preventScroll:true})
  scrollTo({top:0,behavior:'instant'})
}
window.addEventListener('hashchange',navigate)
history.scrollRestoration='manual'
navigate()
