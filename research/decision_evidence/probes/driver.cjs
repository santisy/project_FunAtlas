// Public controls only. The Python client sends a single plan after each reply from MCP.
const { chromium }=require("playwright")
const assert=require("node:assert/strict")
const { createHash }=require("node:crypto")
const { readFileSync }=require("node:fs")
const { pathToFileURL }=require("node:url")
const { createInterface }=require("node:readline")
const [file,mechanic]=process.argv.slice(2)
const checked="0e00a7af2cfc558449aeef2c26bcaeb118dd7d63bc8ae6fac0ae19dd66846cfa"
const send=v=>process.stdout.write(JSON.stringify(v)+"\n")
async function view(frame) {
  return frame.locator("body").evaluate(body=>{
    const visible=sel=>Array.from(body.querySelectorAll(sel)).filter(el=>
      el.getClientRects().length&&getComputedStyle(el).visibility==="visible")
    const buttons=visible("button")
    if(buttons.length===1&&buttons[0].innerText.trim()==='Replay')
      return {end:visible("h2,h3").at(-1).innerText.trim(),menu:[]}
    return {end:null,menu:buttons.filter(b=>!b.disabled).map(b=>{
      const found=b.innerText.split(/\n/).map(x=>x.trim()).find(s=>/^[1-4]$/.test(s))
      return found?"slot"+found:null
    })}
  })
}

async function main(){
  assert(["spoon","neighbors"].includes(mechanic))
  assert.equal(createHash("sha256").update(readFileSync(file)).digest("hex"),checked)
  const browser=await chromium.launch()
  try{
    const p=await browser.newPage({offline:true,serviceWorkers:"block",viewport:{width:1366,height:950},locale:"en-US"})
    p.setDefaultTimeout(6000)
    const failed=[]
    p.on("request",r=>{if(/^https?:/.test(r.url()))failed.push("network")})
    p.on("pageerror",()=>failed.push("page error"))
    const current=async()=>await (await p.locator('iframe:visible').first().elementHandle()).contentFrame()
    const kind=async f=>(await f.locator("body").innerText()).includes("ON THE SPOON")?"spoon":"neighbors"
    await p.goto(pathToFileURL(file).href)
    let frame=await current()
    if(await kind(frame)!==mechanic){
      await p.getByRole('tab',{name:'Test B'}).click()
      frame=await current()
    }
    assert.equal(await kind(frame),mechanic)
    await frame.getByRole('button',{name:'Skip'}).press('Enter')
    let n=0
    send({build:checked,browser:browser.version(),mechanic})
    for await(const line of createInterface({input:process.stdin})){
      const {prefix,try_suffix}=JSON.parse(line)
      assert(++n<=33 && prefix.length>0)
      if(n>1)await frame.getByRole('button',{name:'Replay'}).press('Enter')
      const plan=prefix.concat(try_suffix)
      const path=[],menus=[]
      while(true){
        const {end,menu}=await view(frame)
        assert.deepEqual(failed,[])
        if(end){
          assert(["Two happy cats!","Order incomplete"].includes(end))
          assert(path.length>=prefix.length)
          send({path,menus,end})
          break
        }
        assert(path.length<5)
        assert.deepEqual(menu,["slot1","slot2","slot3","slot4"])
        const next=plan[path.length]
        if(path.length<prefix.length)assert(menu.includes(next))
        const key=menu.includes(next)?next:menu[0]
        path.push(key)
        menus.push(menu)
        await p.keyboard.press(key.at(-1))
      }
    }
    assert.deepEqual(failed,[])
  }finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})
