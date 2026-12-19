// Offline acceptance, using independently loaded histories from the evidence packet.
const { chromium }=require("playwright")
const assert=require("node:assert/strict")
const { readFileSync }=require("node:fs")
const { gunzipSync }=require("node:zlib")
const { resolve,join }=require("node:path")
const { pathToFileURL }=require("node:url")
const input=pathToFileURL(resolve(process.argv[2]||"dist/FunAtlas-Decision-Lab.html")).href
const dir=join(__dirname,"..","evidence")
const failures=[]

async function frame(browser,width){
  const context=await browser.newContext({
    viewport:{width,height:width<600?844:930},locale:"en-US",offline:true,serviceWorkers:"block"
  })
  const p=await context.newPage()
  p.on("pageerror",e=>failures.push(e.message))
  p.on("console",m=>{if(m.type()==="error") failures.push(m.text().slice(0,150))})
  p.on("request",r=>{if(/^https?:/.test(r.url())) failures.push("external")})
  p.setDefaultTimeout(4200)
  await p.goto(input)
  await p.locator('[data-first="1"]').waitFor()
  await p.evaluate(()=>document.fonts.ready)
  return {context,p}
}

async function sizes(browser,width){
  const {context,p}=await frame(browser,width)
  const click=sel=>p.locator(sel).first().click()
  const nav=async key=>{
    await click('nav a[href="#'+key+'"]')
    await p.locator('nav [aria-current][href="#'+key+'"]').waitFor()
  }
  async function layout(){
    const current=await p.evaluate(()=>({
      width:document.documentElement.scrollWidth, viewport:innerWidth,
      hidden:[...document.querySelectorAll('main button, nav a')].filter(
        e=>e.scrollWidth>e.clientWidth+1).map(e=>e.textContent.trim().slice(0,40))
    }))
    assert.equal(current.width,current.viewport,'page overflow at '+width)
    assert.deepEqual(current.hidden,[],'button overflow at '+width+' '+current.hidden.join(','))
  }
  try{
    await layout()
    await require('./selection-test.cjs')(p,layout,click)
    await click('a[href="#clarify"]')
    await p.locator('#chart-list').waitFor()
    await layout()
    for(const [v,km] of [['sprint','19 km'],['tailwind','22 km'],['unknown','19–22 km']]){
      await click('[data-reply="'+v+'"]')
      assert.equal(await p.locator('.landing b').first().textContent(),km)
      await layout()
    }
    await click('#worked-result summary')
    assert.match(await p.locator('#worked-result pre').textContent(),/clarify_playtest_decision/)
    await layout()
    assert.equal(await p.locator('#chart-list option').count(),8)
    assert.equal(await p.locator('#path-list option').count(),247)
    assert.equal(await p.getAttribute('#disclosure .note','data-next'),'previous')
    await click('#next-field')
    assert.equal(await p.getAttribute('#disclosure .note','data-result'),'closed')
    assert.match(await p.locator('.total-count').textContent(),/1,974/)
    await p.selectOption('#path-list','12133')
    assert.equal(await p.getAttribute('#disclosure .note','data-result'),'preserve')
    await click('#menu-only')
    assert.match(await p.locator('.total-count').textContent(),/140/)
    await click('#disclosure summary')
    await layout()
    await click('#all-facts')
    await click('#show-gap')
    assert.equal(await p.getAttribute('#disclosure .note','data-result'),'mixed')
    assert.equal(await p.locator('#next-field').count(),0)
    assert.equal(await p.locator('.match-list li').count(),2)
    assert.match(await p.locator('.match-list').textContent(),/21223/)
    await layout()
    await nav('cases')
    await require('./review-test.cjs')(p,layout,click)
    const links=JSON.parse(readFileSync(join(dir,"connections.json")))
    assert.equal(await p.locator('[data-group]').count(),80)
    assert.equal(await p.locator('[data-member]').count(),5)
    await layout()
    await click('.rule-box summary')
    assert.match(await p.locator('.rule-box').textContent(),/CC BY-SA 4.0/)
    await click('.account summary')
    await layout()
    const visits=await p.evaluate(pack=>{
      const results=[]
      const menu=[...document.querySelectorAll('[data-group]')].map(r=>r.dataset.group)
      for (const id of menu){
        document.querySelector('[data-group="'+id+'"]').click()
        const article=document.querySelector('#case-detail')
        const evidence=pack.cards[id], node=article.querySelector('.rule-box')
        if(!node.textContent.includes(evidence.statement)||node.querySelector("a").href!==evidence.link)
          throw new Error('Bad rule attribution')
        for(const member of article.querySelectorAll('[data-member]')){
          const n=Number(member.dataset.member)
          const row=pack.links.find(l=>l.slot===n), r=pack.cards[row.player]
          if(row.rule!==id||!member.textContent.includes(r.statement)||!member.textContent.includes(row.receipt)
          ||!member.textContent.includes(r.document)||(member.querySelector('a')?.href??null)!==r.link)
            throw new Error('Wrong player connection at '+n)
          results.push(n)
        }
      }
      return results.sort((a,b)=>a-b)
    },links)
    assert.deepEqual(visits,links.links.map(l=>l.slot))
    await click('#featured')
    assert.equal(await p.locator('[data-group]').count(),7)
    await p.selectOption('#case-genre','idle')
    assert.equal(await p.locator('[data-group]').count(),1)
    await p.locator('#case-query').fill('automatic sowing')
    assert.equal(await p.locator('[data-member]').count(),5)
    await p.locator('#case-query').fill('<img src=x>&"')
    await click('#reset-case')
    await click('#case-detail a[href="#farm"]')
    await p.locator('.terrace').waitFor()
    for(const mode of [0,1,2]){
      await click('[data-stage="'+mode+'"]')
      for(const [idx,n] of [0,1,4].entries()){
        await click('[data-field="'+idx+'"]')
        assert.equal(await p.locator('.crop').count(),n)
        assert.equal(await p.locator('.erased').count(),mode?0:n)
        assert.equal(await p.locator('.constraint .fail').count(),mode?0:(n?2:1))
        await layout()
      }
    }
    assert.match(await p.locator('.farm-side').textContent(),/Client 2 still sees 5/)
    await click('#progress')
    assert.equal(await p.locator('.erased').count(),4)
    await require("./choice-test.cjs")(p,layout,click)
    await click('#farm-origin')
    await p.locator('#case-detail').waitFor()
    assert.equal(await p.locator('[data-member]').count(),5)
    await nav('findings')
    await click('[data-first="2"]')
    await p.locator('.game').waitFor()
    assert.equal(await p.locator(".counters b").first().textContent(),"15")
    await click('[data-fly="3"]')
    await p.getByText('Mail delivered',{exact:true}).waitFor()
    await click(".ending button")
    await click('#future')
    await layout()
    assert.equal(await p.locator(".closed").count(),2)
    await click('[data-fly="1"]')
    await click('[data-fly="1"]')
    assert.match(await p.locator('.mailer h2').textContent(),/^Short by/)
    await click('[data-jump="11"]')
    await layout()
    await click('[data-build="6"]')
    await layout()
    await nav('timing')
    await require('./timing-test.cjs')(p,layout,click)
    await require("./probe-test.cjs")(p,layout,click,width)
    await require("./series-test.cjs")(p,layout,click,width)
    await require("./proof-test.cjs")(p,layout,click)
    await nav('rules')
    for(const t of [0,8,9,24,32]){
      await click('[data-hour="'+t+'"]')
      assert.equal(await p.locator(".readings .item strong").nth(1).textContent(),
        String(Math.min(t,8)*4+Math.min(Math.max(t-8,0),16)))
    }
    for(let i=0;i<4;i++){
      await click('[data-case="'+i+'"]')
      await layout()
      assert.match(await p.locator('#test-readout b').textContent(),i===3?/clarification/:/Counterexample/)
      await click('[data-revision="1"]')
      assert.match(await p.locator('#test-readout b').textContent(),/Within/)
    }
    await nav("sources")
    const records=JSON.parse(readFileSync(join(dir,"precedents.json")))
    assert.equal(await p.locator('[data-src]').count(),24)
    for(const row of records){
      await click('[data-src="'+row.source.key+'"]')
      const article=await p.locator('#source-detail').textContent()
      assert(article.includes(row.game)&&article.includes(row.context.detail))
      assert.equal(await p.locator('#source-detail a').first().getAttribute("href"),row.link)
    }
    await layout()
    await click('[data-kind="boundary"]')
    assert.equal(await p.locator('[data-src]').count(),4)
    await p.locator('#query').fill('<i>unmatched & private</i>')
    await click('#clear')
    await p.locator('#query').fill('test branch')
    assert((await p.locator('#source-detail').textContent()).includes('Tycoon'))
    await click('a[href="#provenance"]')
    await p.locator('#combination').waitFor()
    await layout()
    assert.equal(await p.locator("#combination option").count(),331)
    const summaries=JSON.parse(readFileSync(join(dir,"triads.json")))
    const updates=JSON.parse(readFileSync(join(dir,"triad-changes.json"))).eligible
    const expanded=JSON.parse(readFileSync(join(dir,"format-examples.json"))).records
    const checked=await p.evaluate(({summaries,updates,links,expanded})=>{
      const pick=document.querySelector("#combination")
      let n=0
      for(const row of summaries.rows){
        pick.value=row.cell
        pick.dispatchEvent(new Event("change"))
        const item=links.links.find(r=>r.receipt===row.link)
        const refs=[links.cards[item.rule],links.cards[item.player],updates[row.update]]
        for(const record of refs){
          const display=document.querySelector('#three-docs [data-role="'+record.role+'"]')
          if(!display?.textContent.includes(record.statement)||!display.textContent.includes(record.date)
            ||!display.textContent.includes(record.document)||(display.querySelector("a")?.href??null)!==record.link)
            throw Error('Missing source at '+row.cell)
        }
        if(row.reason&&!document.querySelector('#three-docs').textContent.includes(row.reason))
          throw Error('Lost reason at '+row.cell)
        n++
      }
      for(const entry of expanded){
        document.querySelector('[data-origin="'+entry.position+'"]').click()
        const display=document.querySelector('#extra')
        if(!display.textContent.includes(entry.source.statement)||!display.textContent.includes(entry.addition.detail)
            ||!display.textContent.includes(entry.addition.limit)||display.querySelector("a").href!==entry.source.link)
            throw Error('Wrong context branch')
      }
      return n
    },{summaries,updates,links,expanded})
    assert.equal(checked,331)
    await click('#held-example')
    assert.equal(await p.locator('#combination option').count(),1)
    await p.selectOption('#triad-title','2666510')
    await click('#reset-triples')
    await click('#jump-extra')
    await layout()
    await click('#back-pair')
    await p.locator('#third-source').waitFor()
    await click('#third-source')
    await p.locator('#three-docs').waitFor()
    assert.equal(await p.inputValue('#triad-title'),'363970')
    await layout()
    await nav('log')
    await click('[data-log="13"]')
    await layout()
    assert.match(await p.locator('.refs section').textContent(),/Withheld/)
    await click('#errors')
    assert.equal(await p.locator('#step-menu button').count(),21)
    await click('#step-menu [data-log="18"]')
    assert.match(await p.locator('.refs section').textContent(),/Expected rejection/)
    await nav('audit')
    for(const arm of ["unaided","first"]){
      await click('[data-versus="'+arm+'"]')
      const controls=await p.locator('#pair-filter option').evaluateAll(e=>e.map(x=>[x.value,x.textContent]))
      for(const [value,option] of controls){
        await p.selectOption("#pair-filter",value)
        assert.equal(await p.locator("#pair-menu button").count(),Number(option.match(/\d+/)[0]))
      }
      await layout()
    }
    assert.equal(await p.evaluate(()=>localStorage.length+sessionStorage.length),0)
    console.log(width,'navigation, selection, objections, adjustments and ballots checked')
  }finally{await context.close()}
}

async function histories(browser,opening){
  const {context,p}=await frame(browser,1280)
  const tape=JSON.parse(gunzipSync(readFileSync(join(dir,'sky-'+opening+'.json.gz'))))
  try{
    await p.locator('nav a[href="#flight"]').click()
    await p.locator('[data-build="'+opening+'"]').click()
    await p.getByRole("button",{name:"Restart"}).click()
    await p.locator('#future').click()
    const result=await p.evaluate(nodes=>{
      const get=sel=>document.querySelector(sel)
      const all=sel=>[...document.querySelectorAll(sel)]
      const outcomes=Object.entries(nodes).filter(([,n])=>n.result)
      let count=0,success=0,ends=0
      function check(ok,where){
        if(!ok)throw new Error("Observation disagreement at "+where)
      }
      function visit(path){
        const current=nodes[path]
        count++
        const vals=all(".counters b").map(n=>Number(n.textContent))
        check(vals[0]===current.distance&&vals[1]===current.fuel,path)
        check(Number(get(".game .tag").textContent.split(" ")[0])===current.left,path)
        const cards=all('[data-fly]')
        check(cards.length===current.menu.length,path)
        if(current.result){
          const delivered=current.result==='delivered'
          check(get('.mailer h2').textContent===(delivered?'Mail delivered':'Short by '+(22-current.distance)+' km'),path)
          success+=Number(delivered)
          ends++
        }
        for(let i=0;i<cards.length;i++){
          const step=path+(i+1), offered=all('[data-fly]')[i]
          const leaves=outcomes.filter(([k])=>k.startsWith(step)).map(([,s])=>s)
          const max=Math.max(...leaves.map(v=>v.distance))
          check(offered.classList.contains('possible')===(max>=22),step)
          check(offered.querySelector('.future').textContent.endsWith('Max '+max+' km'),step)
          check(current.menu[i].label.includes(offered.querySelector("b").textContent),step)
          offered.click()
          visit(step)
          get(".actions [data-jump]").click()
        }
      }
      visit("")
      return {count,success,ends}
    },tape.nodes)
    assert.equal(result.count,Object.keys(tape.nodes).length)
    assert.equal(result.ends,tape.replays)
    console.log('Rendered paths',opening,result)
  }finally{await context.close()}
}

;(async()=>{
 const b=await chromium.launch({headless:true})
 try{
  for(const k of [5,6])await histories(b,k)
  for(const size of [1366,940,768,390,320])await sizes(b,size)
  assert.deepEqual(failures,[])
  console.log("Offline browser",b.version(),"passed")
 }finally{await b.close()}
})().catch(err=>{console.error(err,failures);process.exitCode=1})
