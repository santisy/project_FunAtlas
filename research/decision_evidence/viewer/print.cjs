// Use the same offline Chromium as the reader's acceptance test.
const { chromium } = require("playwright")
const { resolve } = require("node:path")
const { lstatSync } = require("node:fs")
const { pathToFileURL } = require("node:url")
const assert = require("node:assert/strict")

async function run() {
  const [input, output] = process.argv.slice(2)
  assert(input.endsWith(".html") && output.endsWith(".pdf"))
  assert(!lstatSync(output, {throwIfNoEntry:false})?.isSymbolicLink())
  const browser = await chromium.launch({headless:true})
  try {
    const context = await browser.newContext({offline:true,serviceWorkers:"block",locale:"en-US"})
    const page = await context.newPage()
    const failures=[]
    page.on("request",r=>{if(/^https?:/.test(r.url()))failures.push("external")})
    page.on("pageerror",e=>failures.push(e.message))
    page.on("console",m=>{if(m.type()==="error")failures.push(m.text().slice(0,100))})
    await page.emulateMedia({media:"print"})
    await page.goto(pathToFileURL(resolve(input)).href)
    const summary=await page.evaluate(async ()=>{
      await document.fonts.ready
      await Promise.all(Array.from(document.images).map(x=>x.decode()))
      return Array.from(document.querySelectorAll("article"),el=>{
        const bottom=el.querySelector("main").getBoundingClientRect().bottom
        const foot=el.querySelector("footer").getBoundingClientRect().top
        return {clearance:Math.floor(foot-bottom),overflow:el.scrollWidth-el.clientWidth}
      })
    })
    console.log(summary)
    assert.equal(summary.length,13)
    assert.deepEqual(failures,[])
    assert(summary.every(r=>r.clearance>=10 && r.overflow<=1),"Check page size")
    await page.pdf({path:output,printBackground:true,preferCSSPageSize:true,tagged:true,outline:true})
  } finally {await browser.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1})
