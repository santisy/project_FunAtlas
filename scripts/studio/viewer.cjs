/* Open a downloaded file with no server, no network and no graphics acceleration. */
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const fs = require("node:fs");
const root = "file:///game/FunAtlas-v0.2.html";
const report = { cases: [], failures: [] };
const hash = (bytes) => crypto.createHash("sha256").update(bytes).digest("hex");

async function run(browser, width, height) {
  const touch = width < 620;
  const page = await browser.newPage({
    viewport: { width, height },
    offline: true,
    hasTouch: touch,
    acceptDownloads: false,
    serviceWorkers: "block",
    reducedMotion: "reduce",
  });
  page.setDefaultTimeout(3200);
  const record = {
    width,
    height,
    touch,
    issues: [],
    external_requests: 0,
    passed: false,
    actions: 0,
    shots: {},
  };
  report.cases.push(record);
  page.on("pageerror", (e) => record.issues.push(e.message.slice(0, 120)));
  page.on("console", (m) => {
    if (m.type() === "error") record.issues.push(m.text().slice(0, 120));
  });
  page.on("request", (r) => {
    if (!r.url().startsWith(root)) record.external_requests++;
  });
  page.on("popup", (p) => {
    record.issues.push("Unexpected popup");
    void p.close();
  });
  async function check(section) {
    const result = await page.evaluate(() => {
      const all = [...document.querySelectorAll("[id]")].map((n) => n.id);
      const visible = [...document.querySelectorAll("button,a,select,input")].filter(
        (n) => n.getBoundingClientRect().width > 0,
      );
      return {
        width: document.documentElement.scrollWidth,
        noDuplicates: all.length === new Set(all).size,
        named: visible.every(
          (n) => !!n.getAttribute("aria-label") || !!n.textContent.trim() || n.labels?.length > 0,
        ),
        local:
          document.querySelectorAll("script[src],iframe,[srcset],link[rel=stylesheet],form[action]")
            .length === 0,
      };
    });
    assert(result.width <= width + 1, section + " horizontal overflow");
    assert(
      result.noDuplicates && result.named && result.local,
      section + " missing label, duplicate id, or dependency",
    );
  }
  async function shot(name) {
    if ((width === 1390 || width === 390) && Object.keys(record.shots).length < 5) {
      const key = (touch ? "phone" : "desktop") + name;
      const bytes = await page.screenshot({
        path: "/output/" + key + ".png",
        animations: "disabled",
      });
      record.shots[key] = hash(bytes);
    }
  }
  const at = (s) => page.locator(s).first();
  async function press(s) {
    if (touch) await at(s).tap();
    else await at(s).click();
    record.actions++;
  }
  async function select(s, v) {
    await at(s).selectOption(v);
    record.actions++;
  }
  async function type(s, v) {
    await at(s).fill(v);
    record.actions++;
  }
  const text = (s) => at(s).innerText();
  try {
    await page.goto(root);
    await check("Guide");
    await shot("Guide");
    assert.equal(await page.locator(".question").count(), 19);
    await press("#connect");
    assert((await text("#modal")).includes("consult_design"));
    await check("MCP");
    await page.keyboard.press("Escape");
    await press(".cta");
    await at("#deck").waitFor({ state: "visible" });
    assert.match(await text("#result"), /29\.3%/);
    assert.match(await text("#result"), /43\.4%/);
    assert.match(await text("#result"), /Neither hand/);
    await select("#energy", "3");
    assert.match(await text("#result"), /14\.1 percentage points/);
    await select("#deck", "20");
    await select("#hand", "7");
    await check("Draw");
    await press('[data-lab="turn"]');
    assert.match(await text("#result"), /legal action 1/);
    assert.match(await text("#result"), /Short by 1/);
    await check("Order");
    await shot("Trace");
    await select("#order", "signal-charge-scout");
    assert.match(await text("#result"), /Needs Ready/);
    await select("#order", "charge-signal-scout");
    await select("#energy", "0");
    assert.match(await text("#result"), /No path/);
    await press('[data-lab="shop"]');
    assert.match(await text("#result"), /too little/);
    await select("#cash", "6");
    assert.match(await text("#result"), /Every allowed/);
    await select("#pool", "9");
    await select("#locks", "2");
    await select("#new-count", "0");
    assert.match(await text("#result"), /Repeating/);
    await check("Refresh");
    await press("#related");
    await at("#study").waitFor({ state: "visible" });
    await type("#question-search", "opening hand");
    await press(".question");
    await press(".lenses button:nth-child(3)");
    assert.match(await text(".lens"), /choices/);
    await press(".lenses button:nth-child(4)");
    assert.match(await text(".lens"), /eligible/);
    await press(".citation");
    assert.match(await text("#modal"), /SHA-256/);
    assert(await page.locator('#modal a[href^="https://"]').count());
    await check("Note");
    await press("#close");
    await type("#question-search", "compoundwordmissing");
    assert.equal(await page.locator(".question").count(), 0);
    await type("#question-search", "");
    assert.equal(await page.locator(".question").count(), 19);
    await press('nav [href="#games"]');
    await at("#game-search").waitFor({ state: "visible" });
    assert.equal(await text("#game-count"), "1,244 games");
    await check("Catalog");
    await shot("Library");
    await press("#next");
    assert.match(await text("#page"), /^2 /);
    await press("#prev");
    await select("#depth", "focus");
    assert.equal(await text("#game-count"), "32 games");
    await type("#game-search", "646570");
    assert.equal(await text("#game-count"), "1 game");
    await press(".game-row");
    await press("#modal .citation");
    await check("Game evidence");
    await shot("Source");
    await press("#back");
    assert.match(await text("#modal"), /Slay the Spire/);
    await press("#close");
    await press("#clear");
    await select("#tag", "Poker");
    assert.equal(await text("#game-count"), "34 games");
    await press("#clear");
    await select("#depth", "empty");
    await select("#topic", "draw");
    assert.equal(await text("#game-count"), "0 games");
    await press("#clear");
    await type("#game-search", "<script>test</script>");
    assert.equal(await text("#game-count"), "0 games");
    await press('nav [href="#tests"]');
    await at("#findings").waitFor({ state: "visible" });
    await check("Evaluation");
    await shot("Results");
    assert.match(await text("#findings"), /no model turns/i);
    await press('nav [href="#guide"]');
    await at("#explore").waitFor({ state: "visible" });
    await press("#explore");
    assert(await page.locator("#question-search:focus").count());
    assert.equal(record.issues.length, 0);
    assert.equal(record.external_requests, 0);
    assert.equal(await page.evaluate(() => localStorage.length + sessionStorage.length), 0);
    record.passed = true;
  } finally {
    await page.close();
  }
}

(async () => {
  const browser = await chromium.launch({
    args: ["--disable-gpu", "--disable-webgl", "--disable-background-networking"],
  });
  try {
    report.browser = browser.version();
    for (const [w, h] of [
      [1390, 945],
      [860, 760],
      [390, 844],
      [320, 660],
      [1190, 715],
    ]) {
      try {
        await run(browser, w, h);
      } catch (e) {
        report.failures.push({
          width: w,
          message: e.message.slice(0, 140),
          at: String(e.stack)
            .split("\n")
            .find((l) => l.includes("viewer.cjs"))
            ?.trim(),
        });
      }
    }
    report.passed = report.failures.length === 0 && report.cases.every((c) => c.passed);
    fs.writeFileSync("/output/viewer.json", JSON.stringify(report, null, 2) + "\n");
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e.message);
  process.exitCode = 1;
});
