// Verify the displayed facts against each raw series. Read and withdrawal are historical.
const assert=require('node:assert/strict')
const {readFileSync}=require('node:fs')
const {join}=require('node:path')
const load=name=>JSON.parse(readFileSync(join(__dirname,'..','evidence',name+'.json')))
const runs=load('series-browser').runs
const study=load('repeat-questions').series

module.exports=async function checkSeries(p,layout,click,width){
  await click('nav a[href="#findings"]')
  await click('a[href="#memory"]')
  await p.locator('#series-chart .barrow').first().waitFor()
  await layout()
  for(const game of ['neighbors','spoon']){
    await click('[data-series-rule="'+game+'"]')
    const both=runs.filter(row=>row.header.mechanic===game)
    for(const i of [0,1,2]){
      await click('[data-series-q="'+i+'"]')
      const el=await p.evaluate(()=>Array.from(document.querySelectorAll('#series-results article'),t=>({
        plays:+t.dataset.plays,ok:t.dataset.confirmed==='true',
        first:JSON.parse(t.querySelector('pre').textContent),last:JSON.parse(Array.from(t.querySelectorAll('pre')).at(-1).textContent)
      })))
      for(const k of [0,1]){
        const [first,n,,,state]=both[k].costs[i]
        const visible=both[k].calls.filter(c=>c.arguments.request.action==='observe'&&
          c.result.report.original.map(x=>x.at(-1)).join('')===first)
        assert.deepEqual(el[k],{plays:n,ok:state==='confirmed',first:visible[0],last:visible.at(-1)})
      }
      await layout()
    }
    await click('#series-toggle')
    assert.deepEqual(JSON.parse(await p.locator('#series-dispute pre').textContent()),both[1].calls.slice(-2))
    await click('#series-dispute details summary')
    await layout()
    await click('#series-toggle')
  }
  await click('#series-results summary')
  await layout()
  if(width!==1366)return
  const compact=Object.fromEntries(Object.entries(study).map(([key,v])=>[key,{
    all:{counts:v.counts,incoming:Object.values(v.games).reduce((n,t)=>n+t.incoming,0)},
    ...Object.fromEntries(Object.entries(v.games).map(([game,t])=>[game,{counts:t.counts,incoming:t.incoming}]))
  }]))
  const n=await p.evaluate(data=>{
    const $=s=>document.querySelector(s)
    const set=(key,v)=>{
      const el=$('#series-'+key)
      el.value=v
      el.dispatchEvent(new Event('change'))
    }
    let n=0
    for(const [key,sets] of Object.entries(data)){
      const [seed,priority]=key.split('-')
      set('seed',seed)
      set('priority',priority)
      for(const [game,group] of Object.entries(sets)){
        set('table',game)
        for(const slice of ['all','unseen']){
          set('slice',slice)
          const target=group.counts[slice],full=group.counts.all
          const bars=[...document.querySelectorAll('#series-chart .barrow b')]
          const shown=$('.series-cost h2').textContent.replaceAll(',','').split(' → ').map(Number)
          if(!$('#series-chart h3').textContent.includes(target.losses.toLocaleString('en-US')))throw Error('Wrong slice')
          for(const [i,arm] of ['isolated','retained'].entries()){
            if(+bars[i].textContent.replaceAll(',','')!==target[arm].proofs.at(-1))throw Error('Wrong proof count')
            if(shown[i]!==full[arm].cost+group.incoming)throw Error('Wrong played cost')
          }
          n++
        }
      }
    }
    return n
  },compact)
  assert.equal(n,60)
  console.log('Series budget comparisons',n)
}
