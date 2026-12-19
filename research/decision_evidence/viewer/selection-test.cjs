// Compare every interactive choice with the separate calculation.
const assert = require('node:assert/strict')
const {readFileSync}=require('node:fs')
const {join}=require('node:path')
const expected=JSON.parse(readFileSync(join(__dirname,'..','evidence','selection-check.json')))

module.exports=async(p,layout,click)=>{
  assert.equal(await p.inputValue('#filter-rule'),'rewrite_equal')
  assert.equal(await p.inputValue('#filter-population'),'all')
  assert.equal(await p.locator('#filter-rule option').count(),9)
  assert.match(await p.textContent('#filter-result'),/60.7%/)
  const reader=p.locator('#filter-result')
  for(const group of ['all','less']){
    await p.selectOption('#filter-population',group)
    const block=expected[group]
    for(const [key,r] of Object.entries({...block.policies,...block.diagnostics})){
      await p.selectOption('#filter-rule',key)
      const values=await reader.locator('strong').allTextContents()
      assert.deepEqual(values,[
        r.sources+' / '+block.policies.selected.sources,
        r.direct+' / '+r.sources,
        ...[r.games,r.wins,r.losses,r.unresolved].map(String)
      ])
      const copy=await reader.textContent()
      assert.equal(copy.includes('Hindsight only'),Object.hasOwn(block.diagnostics,key))
      assert.ok(copy.includes('across '+block.n+' briefs'))
      assert.ok(copy.includes('removed '+r.removed_wins+' wins and '+r.removed_losses+' losses'))
      assert.ok(copy.includes('flagged '+r.flags+' proposal'))
      await click('#filter-backup summary')
      const result=JSON.parse(await p.textContent('#filter-backup pre'))
      assert.deepEqual(result,{group,method:key,slots:block.n,neededForTenPoints:block.needed,...r})
      await layout()
    }
  }
}
