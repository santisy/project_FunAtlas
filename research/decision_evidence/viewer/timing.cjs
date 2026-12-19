// Inspect every five-button ending through the offline reader's own controls.
const { chromium }=require("playwright")
const assert=require("node:assert/strict")
const { readFileSync }=require("node:fs")
const { gunzipSync }=require("node:zlib")
const { resolve,join }=require("node:path")
const { pathToFileURL }=require("node:url")
const file=pathToFileURL(resolve(process.argv[2]||"dist/FunAtlas-Decision-Lab.html")).href
const evidence=name=>readFileSync(join(__dirname,'..','evidence',name))
const conflicts=JSON.parse(evidence('conflicts.json')).tables

async function check(p,mode){
  const {nodes}=JSON.parse(gunzipSync(evidence(mode+'-chromium.json.gz')))
  const wins=Object.keys(nodes).filter(k=>nodes[k].result==='Two happy cats!').sort()
  const endings=Object.keys(nodes).filter(k=>nodes[k].result).sort()
  await p.locator('[data-mechanic="'+mode+'"]').click()
  const result=await p.evaluate(({wins,endings,rows})=>{
    const query=s=>document.querySelector(s)
    const list=s=>[...document.querySelectorAll(s)]
    const select=(key,val)=>query('[data-'+key+'="'+val+'"]').click()
    const distinct=new Set()
    let reads=0,cards=0,repairs=0,proofs=0
    function visit(prefix){
      const at=prefix.length+1
      if(at<=5){
        for(const digit of '1234'){
          if(query('[data-turn][aria-pressed=true]').dataset.turn!==String(at))select('turn',at)
          if(query('[data-serve][aria-pressed=true]').dataset.serve!==digit)select('serve',digit)
          const n=wins.filter(w=>w.startsWith(prefix+digit)).length
          const label=query('[data-serve][aria-pressed=true]')
          if(+label.dataset.wins!==n||!label.querySelector('small').textContent.startsWith(n?String(n):'No '))
            throw Error('Wrong number of continuations after '+prefix+digit)
          cards++
          visit(prefix+digit)
        }
        return
      }
      const path=prefix
      const step=[1,2,3,4,5].find(i=>!wins.some(w=>w.startsWith(path.slice(0,i))))||0
      const entry=query('#last-call').dataset
      if(entry.attempt!==path||+entry.before!==step||
         list('.move-row b').map(b=>b.textContent.slice(-1)).join('')!==path)throw Error('Incorrect path or move at '+path)
      reads++
      const rescue=query('[data-solution]')?.dataset.solution
      if(!step){
        if(!query('.victory-note')||rescue||query('.last-move'))throw Error('False loss at '+path)
        return
      }
      const blocked=path.slice(0,step)
      const row=rows[blocked]
      distinct.add(blocked)
      const options=wins.filter(w=>w.startsWith(blocked.slice(0,-1)))
      const single=options.filter(w=>w.slice(step)===path.slice(step))
      if(!row||rescue!==(single[0]||options[0])||query('.last-move').dataset.turn!==String(step))
        throw Error('Wrong repair at '+path)
      if(single.length)repairs++
      const proof=list('.witness-grid button').map(b=>b.dataset.proof).sort()
      if(String(proof)!==String([row.miso,row.nori].filter(Boolean).sort()))throw Error('Wrong witnesses at '+path)
      const lost=list('.ending-list button').map(b=>b.dataset.proof)
      if(lost.length!==row.endings||String(lost)!==String(endings.filter(k=>k.startsWith(blocked))))
        throw Error('Missing continuation at '+path)
      proofs+=lost.length
    }
    visit("")
    return {reads,cards,repairs,proofs,distinct:distinct.size}
  },{wins,endings,rows:conflicts[mode].rows})
  assert.equal(result.reads,endings.length)
  assert.equal(result.cards,Object.keys(nodes).length-1)
  assert.equal(result.distinct,Object.keys(conflicts[mode].rows).length)
  assert.equal(result.repairs,mode==='neighbors'?237:258)
  console.log(mode,result)
}

;(async()=>{
  const b=await chromium.launch()
  try{
    const p=await b.newPage({offline:true,serviceWorkers:"block"})
    const errors=[]
    p.on('pageerror',e=>errors.push(e.message))
    p.on('request',r=>{if(/^https?:/.test(r.url()))errors.push('external')})
    await p.goto(file+'#timing')
    for(const mode of ['spoon','neighbors'])await check(p,mode)
    assert.deepEqual(errors,[])
    console.log('All observed dinner paths checked',b.version())
  }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
