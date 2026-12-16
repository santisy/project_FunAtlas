/* Exercise the exported file offline, including a round trip into a maker's brief. */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { gunzipSync } = require("node:zlib");
const playwright = require("playwright");
const [engine = "chromium", folder] = process.argv.slice(2);
const file = path.resolve(__dirname, "../../../dist/FunAtlas-v0.5-explorer.html");
const format = (n) => n.toLocaleString("en-US");

async function check() {
  assert(["chromium", "webkit", "firefox"].includes(engine));
  const html = await fs.readFile(file, "utf8");
  const blob = html.match(/id="embedded" type="application\/octet-stream">([A-Za-z0-9+/=]+)</)[1];
  const data = JSON.parse(gunzipSync(Buffer.from(blob, "base64")));
  const refs = new Map(data.evidence.map((r) => [r.key, r]));
  const options =
    engine === "chromium"
      ? { args: ["--disable-gpu", "--disable-webgl"] }
      : { executablePath: playwright[engine].executablePath() };
  const browser = await playwright[engine].launch(options);
  const issues = [];
  try {
    const page = await browser.newPage({
      offline: true,
      viewport: { width: 1360, height: 990 },
      reducedMotion: "reduce",
    });
    page.setDefaultTimeout(16000);
    page.on("request", (r) => {
      if (/^https?:/.test(r.url())) issues.push("External request");
    });
    page.on("pageerror", (e) => issues.push(`${e.name} · ${e.message.slice(0, 120)}`));
    page.on("console", (msg) => {
      if (msg.type() === "error") issues.push(msg.text().slice(0, 100));
    });
    await page.addInitScript(() => {
      Object.defineProperty(navigator, "clipboard", {
        configurable: true,
        value: {
          writeText: async () => {
            throw Error("Simulate denied clipboard");
          },
        },
      });
    });
    const mode = (type) => page.locator(`button[data-mode=${type}]`).click();
    const cards = page.locator("#results article");
    const contains = async (locator, value) =>
      assert((await locator.innerText()).includes(value), value);
    const measure = async () => {
      const errors = await page.evaluate(() => {
        const candidates = document.querySelectorAll(
          "main,header,.hero,.controls,article,.pair,.dialog-top,dialog[open],dialog[open] .body,button",
        );
        const overflow = [...candidates]
          .filter((n) => n.clientWidth > 0 && n.scrollWidth > n.clientWidth + 2)
          .map((n) => n.id || n.className || n.tagName);
        if (document.documentElement.scrollWidth > innerWidth + 1) overflow.push("body");
        return overflow;
      });
      assert.deepEqual(
        errors,
        [],
        `Unexpected horizontal scroll at ${page.viewportSize().width} px / ${errors.join(", ")}`,
      );
    };
    const lookup = async (query) => {
      await page.fill("#lookup", query);
      await page.waitForFunction((q) => document.querySelector("#lookup").value === q, query);
      await page.waitForFunction(() => document.querySelector("#count").textContent === "1 record");
    };

    await page.goto(pathToFileURL(file).href);
    await page.waitForSelector("#selection");
    const total = `${format(data.evidence.length)} records`;
    assert.equal(await page.innerText("#count"), total);
    await contains(cards.first(), "The Elision Effect");
    await contains(cards.nth(1), "Spring Tales");
    if (folder) {
      await fs.mkdir(folder, { recursive: true });
      // WebKit's Playwright screenshot helper injects a style rejected by the file's CSP.
      if (engine === "chromium") await page.screenshot({ path: path.join(folder, `${engine}.png`) });
    }
    await measure();
    for (const { width, height } of [
      { width: 1024, height: 768 },
      { width: 390, height: 844 },
      { width: 320, height: 698 },
    ]) {
      await page.setViewportSize({ width, height });
      await measure();
      await cards.first().locator(".read").click();
      await page.waitForSelector("#detail[open]");
      await measure();
      await page.keyboard.press("Escape");
      await page.waitForSelector("#detail", { state: "hidden" });
    }
    await page.setViewportSize({ width: 1230, height: 900 });
    const chosen = cards.first().locator(".save");
    await chosen.click();
    assert.equal(await page.innerText("#pins"), "1");
    await mode("behavior");
    assert.equal(await page.innerText("#count"), `${format(data.version.highlights.behavior)} records`);
    await page.selectOption("#genre", "puzzle");
    await contains(cards.first(), "The Elision Effect");
    await page.selectOption("#source", "announcement");
    assert.equal(await page.getAttribute("[data-mode=all]", "aria-pressed"), "true");
    const changes = data.evidence.filter((r) => r.source === "announcement" && r.genre === "puzzle");
    assert.equal(await page.innerText("#count"), `${format(changes.length)} records`);
    await page.click("#reset");
    await mode("opposed");
    assert.equal(await page.innerText("#count"), `${format(data.contrasts.length)} pairs`);
    const view = data.contrasts[0];
    for (const key of [view.positive, view.negative]) {
      await contains(cards.first(), refs.get(key).statement);
      await page.locator(`[data-save="${key}"]`).first().click();
    }
    assert.equal(await page.innerText("#pins"), "3");
    await page.setViewportSize({ width: 320, height: 698 });
    await measure();
    await page.setViewportSize({ width: 1300, height: 960 });
    await mode("all");
    const wiki = data.evidence.find((r) => r.wiki);
    await lookup(wiki.key);
    await contains(cards.first(), wiki.game);
    await cards.first().locator(".read").click();
    await contains(page.locator("#full"), wiki.wiki.credit);
    assert.equal(await page.locator("#full a").count(), 3);
    await page.click("#full .save");
    await page.click("#full .read");
    assert.equal(await page.inputValue("#lookup"), String(wiki.app));
    const expected = data.evidence.filter((r) => r.app === wiki.app).length;
    assert.equal(
      await page.innerText("#count"),
      format(expected) + (expected === 1 ? " record" : " records"),
    );
    await page.fill("#lookup", "<img src=x onerror=alert(1)>zz42xy");
    await page.waitForSelector(".empty");
    assert.equal(await page.locator("#results img").count(), 0);
    await page.click(".empty button.primary");
    await mode("catalog");
    assert.equal(await page.innerText("#count"), `${format(data.games.length)} games`);
    const only = data.games.find((g) => g.note_keys.length === 0 && g.lead_keys.length === 0);
    assert(only);
    await page.fill("#lookup", String(only.app));
    await page.waitForFunction(() => document.querySelector("#count").textContent === "1 game");
    await contains(cards.first(), "0 notes and 0 store leads");
    await page.click("#reset");
    await page.click("#next");
    assert.match(await page.innerText("#page"), /^2 of /);
    await page.click("#prev");
    assert.match(await page.innerText("#page"), /^1 of /);
    await page.click("#brief");
    const question = "Would an optional clue change when players ask for help?";
    await page.fill("#question", question);
    await page.fill("#constraint", "A hint never spends a move.");
    await page.click("#copy");
    await contains(page.locator("#message"), "Clipboard unavailable");
    const prompt = await page.inputValue("#prompt");
    assert(prompt.includes(question) && prompt.includes("inspect_evidence"));
    await measure();
    const pending = page.waitForEvent("download");
    await page.click("#download");
    const output = await pending;
    const packet = JSON.parse(await fs.readFile(await output.path(), "utf8"));
    assert(prompt.endsWith(JSON.stringify(packet, null, 2)));
    assert.equal(packet.dataset, data.version.dataset);
    assert.equal(packet.maker.question, question);
    assert.equal(packet.references.length, 4);
    for (const r of packet.references) {
      const row = refs.get(r.key);
      assert.deepEqual(
        r,
        Object.fromEntries(
          data.brief.fields.filter((f) => Object.hasOwn(row, f)).map((f) => [f, row[f]]),
        ),
      );
    }
    assert.deepEqual(packet.references.at(-1).wiki, wiki.wiki);
    assert.equal(packet.wiki_notice, data.notice);
    if (folder) await output.saveAs(path.join(folder, `${engine}.json`));
    await page.locator("#saved button").first().click();
    assert.equal(await page.innerText("#pins"), "3");
    await page.click("#handoff [data-close]");
    await mode("system");
    const keys = await cards.locator(".save").evaluateAll((nodes) => nodes.map((n) => n.dataset.save));
    for (const k of keys.slice(0, 6)) await page.locator(`#results [data-save="${k}"]`).click();
    assert.equal(await page.innerText("#pins"), "8");
    await contains(page.locator("#toast"), "Brief full");
    await page.click("#notice");
    await page.waitForSelector("#credits[open]");
    await contains(page.locator("#wiki"), "Creative Commons");
    await page.click("#guide [data-close]");
    await page.reload();
    await page.waitForSelector("#selection");
    assert.equal(await page.innerText("#pins"), "0");
    await page.click("#brief");
    assert(await page.isDisabled("#download"));
    assert.equal(await page.inputValue("#constraint"), "");
    assert.deepEqual(issues, []);
    console.log(engine, data.version.dataset, total, "browser and brief checks passed");
  } finally {
    if (issues.length) console.error(issues);
    await browser.close();
  }
}
check().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
