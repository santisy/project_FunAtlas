// Black-box walk of the fixed one-round release. Read only displayed controls and labels.
const assert = require('node:assert/strict')
const {chromium,webkit} = require('playwright')
const {createHash} = require('node:crypto')
const {readFileSync,writeFileSync,mkdirSync,existsSync} = require('node:fs')
const {join,resolve}=require('node:path')
const {gunzipSync}=require('node:zlib')
const {pathToFileURL}=require('node:url')
const base=resolve('.cache/work/decision_evidence/timing')
const build=join(base,'noodle.html')
const pin='0e00a7af2cfc558449aeef2c26bcaeb118dd7d63bc8ae6fac0ae19dd66846cfa'
const hash=data=>createHash('sha256').update(data).digest('hex')
const engine=process.argv.includes('--webkit')?'webkit':'chromium'
const sample=process.argv.includes('--sample')||engine==='webkit'
const victories=process.argv.includes('--victories')
assert(!victories||engine==='webkit')
const route=n=>n.toString(4).padStart(5,'0').replace(/[0-3]/g,c=>String(+c+1))
function walks(rule){
  if(victories){
    const archive=join(__dirname,'..','evidence',rule+'-chromium.json.gz')
    const source=JSON.parse(gunzipSync(readFileSync(archive)))
    assert.equal(source.build,pin)
    const paths=Object.keys(source.nodes).filter(k=>source.nodes[k].result==='Two happy cats!').sort()
    assert.equal(paths.length,30)
    return paths
  }
  return sample?[0,29,111,219,437,720,775,1023].map(route):Array.from({length:1024},(_,i)=>route(i))
}

function store(name,value){
  const file=join(base,name+'.json')
  const body=JSON.stringify(value)+'\n'
  if(existsSync(file))assert.equal(hash(readFileSync(file)),hash(body),'Changed trial')
  else writeFileSync(file,body,{flag:'wx',mode:0o600})
  return hash(body)
}
async function view(frame,step){
  const body=frame.locator('body')
  const read=()=>body.evaluate(el=>{
    const lines=s=>s.replaceAll('♥','').split(/\n/).map(x=>x.trim()).filter(Boolean)
    const shown=selector=>Array.from(el.querySelectorAll(selector)).filter(e=>e.getClientRects().length&&getComputedStyle(e).visibility==='visible')
    const tickets=shown('[aria-label]').filter(e=>e.getAttribute('aria-label')==='The shared order'||/^(Miso|Nori) order/.test(e.getAttribute('aria-label')))
    const menu=shown('button').map(b=>({label:b.getAttribute('aria-label'),text:lines(b.innerText),disabled:b.disabled}))
    const count=el.innerText.match(/(\d+) plays? left/i)
    const headings=shown('h2,h3').map(e=>e.innerText.trim()).filter(Boolean)
    const replay=menu.length===1&&menu[0].text.join(' ')==='Replay'
    return {
      board:tickets.map(e=>({label:e.getAttribute('aria-label'),text:lines(e.innerText)})),
      menu:replay?[]:menu,left:count?+count[1]:null,
      result:replay?headings.at(-1):null
    }
  })
  const state=await read()
  if(step===5){
    assert(state.result&&state.menu.length===0)
    assert(state.left===null||state.left===0)
  }else{
    assert.equal(state.left,5-step,'Play count')
    assert.equal(state.result,null)
    assert.equal(state.menu.length,4,'Menu size')
    assert(state.menu.every(b=>b.label&&b.text.length&&!b.disabled))
  }
  assert(state.board.length===1||state.board.length===2,'Missing board')
  return state
}
async function walk(browser,rule){
  const sequences=walks(rule)
  const context=await browser.newContext({
    offline:true,serviceWorkers:'block',viewport:{width:1366,height:950},locale:'en-US'
  })
  const p=await context.newPage()
  p.setDefaultTimeout(6000)
  const failed=[]
  p.on('pageerror',()=>failed.push('page error'))
  p.on('request',r=>{if(/^https?:/i.test(r.url()))failed.push('network')})
  const active=async()=>await (await p.locator('iframe:visible').first().elementHandle()).contentFrame()
  const identity=async frame=>(await frame.locator('body').innerText()).includes('ON THE SPOON')?'spoon':'neighbors'
  try{
    await p.goto(pathToFileURL(build).href)
    let f=await active()
    if(await identity(f)!==rule){
      await p.getByRole('tab',{name:'Test B'}).click()
      f=await active()
    }
    assert.equal(await identity(f),rule,'Wrong opening')
    await f.getByRole('button',{name:'Skip'}).press('Enter')
    const nodes={}
    let repeated=0
    for(const [idx,trace] of sequences.entries()){
      if(idx)await f.getByRole('button',{name:'Replay'}).press("Enter")
      for(let step=0;step<=5;step++){
        if(step)await p.keyboard.press(trace[step-1])
        const path=trace.slice(0,step)
        const observed=await view(f,step)
        if(Object.hasOwn(nodes,path)){
          if(JSON.stringify(observed)!==JSON.stringify(nodes[path])){
            store('mismatch-'+rule+'-'+engine,{path,observed,earlier:nodes[path]})
            throw new Error('Repeated prefix differed '+path)
          }
          repeated++
        }else nodes[path]=observed
        assert.deepEqual(failed,[])
      }
      if((idx+1)%128===0)console.log(rule,idx+1,'walks',Object.keys(nodes).length,'positions')
    }
    if(!sample)assert.equal(Object.keys(nodes).length,1365)
    const log={build:pin,engine,version:browser.version(),rule,sample,sequences:sequences.length,repeated,nodes}
    const id=store(rule+'-'+engine+(victories?'-victories':sample?'-sample':''),log)
    console.log('completed',rule,id,Object.keys(nodes).length,'positions',repeated,'repeats')
  }finally{await context.close()}
}
;(async()=>{
  assert.equal(hash(readFileSync(build)),pin,'Unexpected offline file')
  mkdirSync(base,{recursive:true})
  const b=engine==='webkit'
    ? await webkit.launch({executablePath:webkit.executablePath()})
    : await chromium.launch()
  try{
    const done=await Promise.allSettled(['spoon','neighbors'].map(rule=>walk(b,rule)))
    for(const v of done)if(v.status==='rejected')console.error(v.reason)
    assert(done.every(v=>v.status==='fulfilled'))
  }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
