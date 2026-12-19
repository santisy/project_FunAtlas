// Exercise the historical and cross-rule evidence in the offline reader.
const {readFileSync}=require("node:fs")
const assert=require("node:assert/strict")
const {join}=require("node:path")
const base=join(__dirname,'..')
const proof=key=>JSON.parse(readFileSync(join(base,'certificates','examples',key+'.json')))
const outcomes=JSON.parse(readFileSync(join(base,'evidence','proof-audit.json'))).studies
const played=JSON.parse(readFileSync(join(base,'evidence','proof-switch.json'))).variants
module.exports=async function checkProof(p,layout,click){
  for(const rule of ['neighbors','spoon']){
    await click('[data-series-rule="'+rule+'"]')
    for(let j=1;j<=3;j++){
      await click('[data-series-q="'+(j-1)+'"]')
      const shown=JSON.parse(await p.locator('#series-evidence pre').textContent())
      assert.deepEqual(shown,proof(rule+'-'+j))
    }
  }
  await click('a[href="#proof"]')
  await p.locator('#proof-toggle').waitFor()
  await layout()
  assert.equal(await p.locator('#proof-matrix [data-case]').count(),2)
  await click('#proof-toggle')
  assert.equal(await p.locator('#proof-matrix [data-case]').count(),3)
  for(const k of ['fewest','latest']){
    await click('[data-cert-goal="'+k+'"]')
    const records=(await p.locator('#proof-records pre').allTextContents()).map(x=>JSON.parse(x))
    assert.deepEqual(records,[proof('neighbors-'+k),proof('spoon-'+k),played])
    const metric=outcomes[k].all
    const actual=(await p.locator('.proof-counts b').allTextContents()).map(s=>+s.replaceAll(',',''))
    assert.deepEqual(actual,[metric.proofs,metric.stable_pair,metric.retest.better_alternative])
    await click('#proof-records details summary')
    assert.equal(await p.locator('.proof-list button').count(),17)
    for(const item of played){
      const key=item.header.mechanic
      for(const path of ['33414','33124','33412']){
        const gold=item.plays.find(r=>r.path.map(x=>x.at(-1)).join('')===path)
        const text=await p.locator('#proof-matrix [data-route="'+key+'-'+path+'"]').textContent()
        assert(text.includes(gold.end==='Two happy cats!'?'Win':'Loss'))
      }
    }
    await layout()
  }
  await click('#proof-toggle')
  assert.equal(await p.locator('#proof-matrix [data-case="33412"]').count(),0)
  await click('#proof-toggle')
  await click('#proof-matrix [data-route="spoon-33412"]')
  await p.locator('#last-call').waitFor()
  assert.equal(await p.getAttribute('#last-call','data-attempt'),'33412')
  assert.equal(await p.getAttribute('#last-call','data-before'),'0')
  await click('[data-mechanic="neighbors"]')
  assert.equal(await p.getAttribute('#last-call','data-before'),'3')
  await layout()
}
