// Replay the displayed question strategy with each of the 1,976 inputs as the user.
const { chromium }=require("playwright")
const { join,resolve }=require("node:path")
const { pathToFileURL }=require("node:url")
const { readFileSync }=require("node:fs")
const { createHash }=require("node:crypto")
const assert=require("node:assert/strict")
const file=pathToFileURL(resolve(process.argv[2]||"dist/FunAtlas-Decision-Lab.html")).href
const read=name=>JSON.parse(readFileSync(join(__dirname,"..","evidence",name+".json")))
const first=read("questions")
const last=read("history")

;(async()=>{
  const b=await chromium.launch()
  try{
    const p=await b.newPage({offline:true,serviceWorkers:"block"})
    const failures=[]
    p.on("pageerror",e=>failures.push(e.message))
    p.on("request",r=>{if(/^https?:/.test(r.url()))failures.push("external")})
    await p.goto(file+"#clarify")
    await p.waitForSelector("#chart-list")
    // Start from the menu alone with all four fields available.
    let total=0
    for(const [name,table] of Object.entries(first.observations)){
      await p.selectOption("#chart-list",name)
      const observed=await p.evaluate(()=>{
        const get=q=>document.querySelector(q)
        const splitter=get("#path-list")
        const output={}
        for(const option of splitter.options){
          const path=option.value
          splitter.value=path
          splitter.dispatchEvent(new Event("change"))
          get("#menu-only").click()
          const asked=[]
          while(get("#next-field")){
            const value=get("#disclosure .note").dataset.next
            if(!value||asked.includes(value)||asked.length>=4)throw Error("Invalid request")
            asked.push(value)
            get("#next-field").click()
          }
          const outcome=get("#disclosure .note").dataset.result
          const moves=outcome==="preserve"?get("#disclosure h3").textContent.split(" or ").map(
             key=>key.toLowerCase().replaceAll(" ","-")):[]
          output[path]={ask:asked,moves,outcome}
        }
        return output
      })
      assert.deepEqual(Object.keys(observed).sort(),Object.keys(table).sort())
      const json="{"+Object.keys(observed).sort().map(k=>JSON.stringify(k)+":"+JSON.stringify(observed[k])).join(",")+"}"
      const hash=createHash("sha256").update(json).digest("hex")
      assert.equal(hash,last.tables[name].adaptive.log)
      const questions=Object.values(observed).reduce((n,v)=>n+v.ask.length,0)
      assert.equal(questions,last.tables[name].adaptive.total)
      total+=questions
      console.log(name,Object.keys(table).length,"positions",questions,"questions")
    }
    assert.equal(total,3110)
    assert.deepEqual(failures,[])
    console.log("All four-field question traces match",b.version())
  }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
