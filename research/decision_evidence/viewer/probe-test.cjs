// Follow the eight recordings and compare every displayed result to the transport log.
const assert=require("node:assert/strict")
const {readFileSync}=require("node:fs")
const {join}=require("node:path")
const load=k=>JSON.parse(readFileSync(join(__dirname,"..","evidence",k+".json")))
const runs=load('probe-browser').runs
const results=load('probe-costs')
const counts=Object.fromEntries(Object.entries({...results.tables,all:results.all}).map(
  ([k,t])=>[k,t.policies]))

module.exports=async function probeCheck(p,layout,click,width){
  await click('a[href="#probes"]')
  await p.locator('#probe-step').waitFor()
  await layout()
  await click('#probe-first')
  assert.equal(await p.inputValue('#probe-step'),'0')
  await click('#play-next')
  assert.equal(await p.inputValue('#probe-step'),'1')
  await click('#probe-prev')
  assert.equal(await p.inputValue('#probe-step'),'0')
  await click('#probe-final')
  assert.equal(await p.getAttribute('.replay-proof','data-status'),'budget_exhausted')
  await layout()
  await click('.replay-pair summary')
  await layout()
  await click('#probe-selected')
  assert.equal(await p.getAttribute('.replay-proof','data-status'),'confirmed')
  assert.match(await p.locator('.replay-proof').textContent(),/1–1–3–1–3/)
  await click('[data-priority="fewest"]')
  assert.match(await p.locator('.replay-proof').textContent(),/1–4–2–1–1/)
  await layout()
  await p.selectOption('#probe-start','3')
  await click('#probe-final')
  await layout()
  await click('.replay-context details>summary')
  await layout()
  if(width===1366){
    const checked=await p.evaluate(({runs,counts})=>{
      const el=sel=>document.querySelector(sel)
      const set=(key,val,ev="change")=>{
        el(key).value=String(val)
        el(key).dispatchEvent(new Event(ev))
      }
      let proof=0,bars=0
      for(const [i,test] of runs.entries()){
        set('#probe-start',Math.floor(i/2))
        el('[data-priority="'+test.priority+'"]').click()
        for(const [j,step] of test.calls.slice(1).entries()){
          set('#probe-step',j,'input')
          const output=step.result
          const found=el('.replay-proof').dataset
          if(+found.count!==output.bound.failed_endings||+found.edits!==output.bound.at_least_edits||
             +found.step!==output.bound.change_by||found.status!==output.status)throw Error('Incorrect bounds')
          if(el('.probe-path.seen').textContent!==step.arguments.request.run.path.map(s=>s.at(-1)).join(''))
            throw Error('Different input sequence')
          const next=output.next_run
          if(next){
            if(el('.probe-path.proposal').textContent!==[...next.prefix,...next.try_suffix].map(s=>s.at(-1)).join(''))
              throw Error('Incorrect reply')
          }else if(el('#play-next'))throw Error('Extra replay')
          if(el('.replay-pair pre').textContent!==JSON.stringify(step,null,2))
            throw Error('Missing response')
          proof++
        }
      }
      for(const [k,table] of Object.entries(counts)){
        set('#probe-table',k)
        for(const metric of ['found','latest','fewest']){
          set('#probe-metric',metric)
          for(let j=0;j<7;j++){
            set('#probe-budget',j)
            for(const [name,v] of Object.entries(table)){
              const bar=el('[data-policy="'+name+'"]')
              if(+bar.dataset.total!==v.counts[metric][j]||
                 +bar.querySelector('b').textContent.replaceAll(',','')!==v.counts[metric][j])
                throw Error('Invalid comparison')
              bars++
            }
          }
        }
      }
      return {proof,bars}
    },{runs,counts})
    assert.deepEqual(checked,{proof:219,bars:630})
    console.log('Browser observations and budget values',checked)
  }
  await click('#probe-selected')
  await click('[data-priority="fewest"]')
  await click('#see-solution')
  await p.locator('#last-call').waitFor()
  assert.equal(await p.getAttribute('#last-call','data-before'),'0')
  assert.equal(await p.getAttribute('#last-call','data-attempt'),'14211')
}
