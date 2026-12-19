// Rebuild the exact menu and outcome census from both rendered browser recordings.
const { chromium }=require("playwright")
const { join,resolve }=require("node:path")
const { pathToFileURL }=require("node:url")
const { readFileSync }=require("node:fs")
const { gunzipSync }=require("node:zlib")
const { createHash }=require("node:crypto")
const assert=require("node:assert/strict")
const file=pathToFileURL(resolve(process.argv[2]||"dist/FunAtlas-Decision-Lab.html")).href
const source=name=>readFileSync(join(__dirname,'..','evidence',name))
const census=JSON.parse(source('outcomes.json'))
function canonical(o){
  if (Array.isArray(o)) return '['+o.map(canonical).join(',')+']'
  if(!o||typeof o!=='object')return JSON.stringify(o)
  return '{'+Object.keys(o).sort().map(k=>JSON.stringify(k)+':'+canonical(o[k])).join(',')+'}'
}

async function verify(p,opening){
  const nodes=JSON.parse(gunzipSync(source('sky-'+opening+'.json.gz'))).nodes
  const table=census.tables['creation-'+(opening-4)+'-733']
  await p.selectOption('#choice-build',String(opening))
  const observed=await p.evaluate(({nodes,columns})=>{
    const one=q=>document.querySelector(q)
    const pick=(id,v)=>{
      const sel=one(id)
      sel.value=v
      sel.dispatchEvent(new Event('change'))
    }
    const result={}
    let questions=0,proofs=0
    for(const option of one('#choice-prefix').options){
      const prefix=option.value
      pick('#choice-prefix',prefix)
      const row={buttons:nodes[prefix].menu.length}
      for(const mode of columns){
        pick('#choice-value',mode)
        if(one('#choice-value').value!==mode)throw Error("Selector mismatch")
        const d=one('#flight-verdict').dataset
        const stats={status:d.status,distinct:+d.distinct,efficient:+d.frontier,options:{},cover_all:[],exclusive:[]}
        const actions=Array.from(document.querySelectorAll(".option-view"))
        questions++
        row.live=0
        row.safe=0
        for(const [i,el] of actions.entries()){
          const action=el.querySelector('h3').textContent.toLowerCase().replaceAll(" ","-")
          const [reached,missed]=Array.from(el.querySelectorAll('.path-key b'),b=>parseInt(b.textContent,10))
          row.live+=Number(reached>0)
          row.safe+=Number(!missed)
          const {losses,best,results,qualified}=el.dataset
          if(+best>0 && +best===stats.efficient)stats.cover_all.push(action)
          if(+losses>0)stats.exclusive.push(action)
          stats.options[action]={reached,missed,eligible:+qualified,distinct:+results,efficient:+best,lost_if_removed:+losses}
          for(const item of el.querySelectorAll('[data-ending]')){
            const path=item.dataset.ending
            const end=nodes[path]
            if(!path.startsWith(prefix+String(i+1))||!end.result)throw Error('Wrong proof path')
            if(item.querySelector('b').textContent!==end.distance+' km · '+end.fuel+' fuel')throw Error('Wrong proof value')
            if(item.querySelector('span').textContent.startsWith('Miss ·')&&end.result==='delivered')throw Error('Incorrect loss')
            if((mode!=='all'&&mode!=='all_cap')&&!item.querySelector('span').textContent.startsWith('Miss ·')&&end.result!=='delivered')throw Error(JSON.stringify({path,prefix,mode,label:item.textContent,result:end.result}))
            proofs++
          }
        }
        stats.cover_all.sort()
        stats.exclusive.sort()
        row[mode]=stats
      }
      result[prefix]=row
    }
    return {result,questions,proofs}
  },{nodes,columns:census.columns.slice(3)})
  assert.equal(observed.questions,247*6)
  for(const [k,row] of Object.entries(observed.result)){
    assert.deepEqual([row.buttons,row.live,row.safe,...census.columns.slice(3).map(key=>census.labels.indexOf(row[key].status))],table.prefixes[k],k)
  }
  const hash=createHash('sha256').update(canonical(observed.result)).digest('hex')
  assert.equal(hash,table.rows)
  console.log("Opening",opening,"questions",observed.questions,"visible examples",observed.proofs)
}

;(async()=>{
  const b=await chromium.launch()
  try{
    const p=await b.newPage({offline:true,serviceWorkers:"block"})
    const failures=[]
    p.on("pageerror",e=>failures.push(e.message))
    p.on("request",r=>{if(/^https?:/.test(r.url()))failures.push("external")})
    await p.goto(file+"#tradeoffs")
    await p.waitForSelector("#flight-verdict")
    for(const mode of [5,6])await verify(p,mode)
    assert.deepEqual(failures,[])
    console.log("Displayed outcome counts agree",b.version())
  }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
