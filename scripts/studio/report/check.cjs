/* Check an offline report in Chromium or WebKit. Chromium also prints a tagged PDF. */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { createHash } = require("node:crypto");
const { chromium, webkit } = require("playwright");
const [file, out, engine = "chromium"] = process.argv.slice(2);
const prefix = path.basename(file, ".html");

async function inspect(browser, width) {
  const page = await browser.newPage({ viewport: { width, height: 960 }, offline: true });
  page.setDefaultTimeout(6000);
  const issues = [];
  page.on("pageerror", (err) => issues.push(err.message));
  page.on("console", (msg) => {
    if (msg.type() === "error") issues.push(msg.text());
  });
  page.on("request", (req) => {
    if (/^https?:/.test(req.url())) issues.push(req.url());
  });
  await page.goto(pathToFileURL(path.resolve(file)).href);
  assert.equal(await page.locator("script,iframe").count(), 0);
  assert.ok(
    await page
      .locator("article a")
      .evaluateAll((links) => links.length > 0 && links.every((a) => a.protocol === "https:" && !a.username)),
  );
  assert.equal(await page.locator("h1").count(), 1);
  assert.equal(await page.locator("meter").count(), 6);
  const sections = await page.locator("main article > section").count();
  assert.equal(await page.locator("nav a").count(), sections);
  assert.ok(sections >= 6);
  const dataset = await page.locator("footer code").innerText();
  assert.match(dataset, /^[0-9a-f]{64}$/);
  assert.ok(await page.locator("header img").evaluate((img) => img.complete && img.naturalWidth));
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
  if (engine === "chromium") {
    await page.screenshot({ path: path.join(out, `cover-${width}.png`) });
    if (width === 1440)
      await page.pdf({
        path: path.join(out, prefix + ".pdf"),
        preferCSSPageSize: true,
        printBackground: true,
        tagged: true,
        outline: true,
      });
  }
  for (let i = 1; i <= sections; i++) {
    const id = "#p" + i;
    const anchor = page.locator("nav a").nth(i - 1);
    assert.equal(await anchor.getAttribute("href"), id);
    assert.ok(await page.locator(id + " h2").innerText());
    await anchor.click();
    assert.equal(new URL(page.url()).hash, id);
    assert.ok(
      await page.locator(id + " h2").evaluate((node) => {
        const rect = node.getBoundingClientRect();
        return rect.top >= -1 && rect.bottom < innerHeight;
      }),
    );
  }
  await page.locator("nav a").first().click();
  assert.ok(Math.abs((await page.locator("#p1").boundingBox()).y) < 3);
  if (engine === "chromium") await page.screenshot({ path: path.join(out, `first-${width}.png`) });
  await page.locator("footer a").click();
  assert.ok((await page.evaluate(() => scrollY)) < 3);
  assert.deepEqual(issues, []);
  await page.close();
  return { width, sections, dataset, externalRequests: 0, overflow: false };
}
(async () => {
  await fs.mkdir(out, { recursive: true });
  const browser = await { chromium, webkit }[engine].launch();
  try {
    const pages = [];
    for (const width of [1440, 1024, 390, 320]) pages.push(await inspect(browser, width));
    const sha256 = createHash("sha256")
      .update(await fs.readFile(file))
      .digest("hex");
    const result = { engine, version: browser.version(), sha256, pages };
    await fs.writeFile(path.join(out, engine + "-report.json"), JSON.stringify(result, null, 2) + "\n");
    console.log(
      engine,
      sha256,
      pages.map((p) => p.width),
    );
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
