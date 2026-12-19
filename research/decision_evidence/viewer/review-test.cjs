// Exercise the report through its public controls and compare it with the source sheets.
const assert = require('node:assert/strict')
const {readFileSync}=require('node:fs')
const {join}=require('node:path')

module.exports=async function testReviews(p,layout,click){
  const read=name=>JSON.parse(readFileSync(join(__dirname,'..','evidence',name+'.json')))
  const expected=read('review-examples')
  await click('main a[href="#reviews"]')
  await p.locator('#review-story').waitFor()
  assert.equal(await p.locator('#review-story option').count(),expected.length)
  await p.selectOption('#review-story', String(expected[0].reading.slot))
  for(const {reading:r,player,rule,receipt} of expected){
    assert.equal(await p.locator('#review-story').inputValue(),String(r.slot))
    const root=p.locator('#review-origin')
    const labels=await root.textContent()
    for(const text of [r.check,r.question,player.statement,rule.statement,r.limit,r.observation,receipt]){
      assert(labels.includes(text), 'Wrong reading for '+r.slot)
    }
    const details=root.locator('.inline-evidence')
    assert.equal(await details.count(),3)
    for(const el of await details.all())await el.locator('summary').first().click()
    const link=root.locator('.document-rule a')
    assert.equal(await link.getAttribute('href'),rule.link)
    assert.equal(await link.getAttribute('rel'),'noreferrer noopener')
    await layout()
    await click('#cycle-story')
  }
  assert.equal(await p.locator('#review-story').inputValue(),String(expected[0].reading.slot))
  const primary=read('review-results').results
  const scope=read('review-scope').groups
  for(const group of ['reference','gap']){
    await click('[data-pool="'+group+'"]')
    for(const level of ['primary','focus','part_or_focus']){
      await click('[data-strength="'+level+'"]')
      const report=level==='primary'?primary[group].summary:scope[group][level]
      const expected=Object.entries(report.methods)
        .filter(([key])=>key!=='partner')
        .map(([key,row])=>[key,(row.at_two??row.alone)+' / '+report.assigned])
      const bars=await p.locator('.review-bar').evaluateAll(rows=>
        Object.fromEntries(rows.map(r=>[r.dataset.arm,r.querySelector('b').textContent])))
      assert.deepEqual(bars,Object.fromEntries(expected))
      await click('#review-series details summary')
      await layout()
    }
  }
  await p.locator('a.skip').focus()
  await p.keyboard.press('Enter')
  assert.equal(await p.evaluate(()=>document.activeElement.id),'content')
  assert.equal(new URL(p.url()).hash,'#reviews')
  await click('main a[href="#cases"]')
  await p.locator('#case-query').waitFor()
}
