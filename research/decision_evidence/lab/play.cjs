// Read only visible controls and counters in the project's published offline demo.
const {chromium} = require('playwright')
const {readFileSync, mkdirSync, writeFileSync, existsSync} = require('node:fs')
const {createHash} = require('node:crypto')
const {pathToFileURL} = require('node:url')
const assert = require('node:assert/strict')
const folder = '.cache/work/decision_evidence/lab'
const build = 'dist/FunAtlas.html'
const pinned = '5cfd953afd4670a8f9dc3a8443b1ff43b9fc9dced01d18929a14e69433c160bb'
const file = pathToFileURL(build).href
const hash = bytes => createHash('sha256').update(bytes).digest('hex')
const controls = 'button[aria-label*=". Fly "]:visible, button[aria-label^="Add "]:visible'
const quick = process.argv.includes('--sample')

function save(path, value) {
  const body = JSON.stringify(value) + '\n'
  if (existsSync(path)) assert.equal(hash(readFileSync(path)), hash(body), 'Changed replay')
  else writeFileSync(path, body, {flag:'wx',mode:0o600})
  return hash(body)
}

async function visible(page) {
  const text = (await page.locator('body').innerText()).replace(/\s+/g,' ')
  const counters = text.match(/Distance (\d+) \/ (\d+) km Fuel (\d+) Flights left (\d+)/)
  assert(counters, 'Missing counters')
  const [, distance, goal, fuel, left] = counters.map(Number)
  const menu = await page.locator(controls).evaluateAll(nodes => nodes.map(b => ({
    label:b.getAttribute('aria-label').replace(/\s+/g,' '),
    text:b.innerText.replace(/\s+/g,' ').trim(),
    disabled:b.disabled
  })))
  const result = text.includes('Mail delivered!') ? 'delivered' :
    text.includes('DELAYED') ? 'short' : null
  assert.equal(goal,22)
  return {distance, fuel, left, result, menu}
}

async function collect(browser, opening) {
  const context = await browser.newContext({
    viewport:{width:1366,height:990},serviceWorkers:'block',offline:true,locale:'en-US'
  })
  const failed = []
  await context.route(/^https?:/i, route => { failed.push('network'); return route.abort() })
  const p = await context.newPage()
  const button = name => p.getByRole('button',{name})
  p.setDefaultTimeout(5000)
  p.on('pageerror', () => failed.push('pageerror'))
  try {
    await p.goto(file)
    const first = await visible(p)
    const matches = state => state.menu[0].label.startsWith('Express. Fly '+opening+' km')
    if (!matches(first)) await button(/^Test B,/).click()
    const initial = await visible(p)
    assert(matches(initial), 'Unrecognized build')
    const counters = state => [state.distance,state.fuel,state.left]
    assert.deepEqual(counters(initial),[0,4,5])
    await button(/^Next/).click()
    await p.locator(controls).first().click()
    assert.deepEqual(counters(await visible(p)),counters(initial),'Tutorial preview consumed resources')
    await button('Start flying').click()
    const pending = ['']
    const nodes = {}
    let replays = 0, repeats = 0
    while (pending.length) {
      const path = pending.pop()
      if (replays) await button(/^Fly again$/).click()
      let prefix = ''
      for (;;) {
        const state = await visible(p)
        if (prefix in nodes) {
          assert.deepEqual(state,nodes[prefix],'Path changed '+opening+' '+prefix)
          repeats++
        } else nodes[prefix] = state
        if (state.result) {
          assert.equal(prefix.length,6,'Unexpected terminal depth')
          assert.equal(state.menu.length,0)
          break
        }
        const count = state.menu.length
        assert(prefix.length < 6 && count > 0 && count <= 6, 'Unexpected menu for '+prefix)
        assert(!state.menu.some(row=>row.disabled), 'Visible disabled control at '+prefix)
        const requested = path[prefix.length]
        if (!requested) {
          for (let j=count; j>1; j--) pending.push(prefix+j)
        }
        const next = Number(requested || 1)
        await p.locator(controls).nth(next-1).click()
        prefix += next
        assert.equal(failed.length,0,'Unexpected external request or script error')
      }
      replays++
      if (quick && replays===3) break
      if (replays%100===0) console.log('Opening',opening,'paths',replays,'nodes',Object.keys(nodes).length)
    }
    assert.equal(failed.length,0)
    const entries = Object.entries(nodes).sort(([a],[b])=>a<b?-1:a>b?1:0)
    const output = {build:pinned,opening,viewport:[1366,990],browser:browser.version(),
      replays,repeats,nodes:Object.fromEntries(entries)}
    console.log('Completed',opening,replays,Object.keys(nodes).length,repeats)
    if (!quick) console.log('Saved',save(folder+'/sky-'+opening+'.json',output))
    else console.log('Example',nodes['1111'])
  } finally {
    await context.close()
  }
}

;(async()=>{
  assert.equal(hash(readFileSync(build)),pinned,'Rebuild the pinned demo first')
  mkdirSync(folder,{recursive:true,mode:0o700})
  const browser = await chromium.launch({headless:true})
  try {
    for (const entry of process.argv.includes('--five') ? [5] : process.argv.includes('--six') ? [6] : [5,6]) {
      await collect(browser,entry)
    }
  } finally {
    await browser.close()
  }
})().catch(error=>{console.error(error);process.exitCode=1})
