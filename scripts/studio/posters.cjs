/* Render data labels with the pinned web font. The illustrations contain no counts. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {pathToFileURL} = require("node:url");

const output = path.resolve(__dirname, "../../docs/v05");
const targets = ["archive", "release"];
const data = JSON.parse(fs.readFileSync(path.join(output, "poster-data.json"), "utf8"));

module.exports = async function posters(browser, write = false) {
  const page = await browser.newPage({ viewport: { width: 1200, height: 1200 }, deviceScaleFactor: 1.5 });
  const attempts = [];
  await page.route(/^https?:/, route => {
    attempts.push(route.request().resourceType());
    return route.abort();
  });
  await page.goto(pathToFileURL(path.resolve(__dirname,"posters.html")).href);
  await page.evaluate(async data => {
    const art = new Image();
    art.src = "../../brand/data-illustrations.png";
    await art.decode();
    if (art.naturalWidth !== 3 * art.naturalHeight) throw Error("Expected three equal sprite frames");
    await Promise.all([...document.images].map(image => image.decode()));
    for (const node of document.querySelectorAll("[data-value]")) {
      const n = node.dataset.value.split(".").reduce((v, key) => v[key], data);
      if (!Number.isSafeInteger(n) || n < 0) throw Error("Missing poster figure");
      node.textContent = n.toLocaleString("en-US");
    }
    await document.fonts.ready;
    if (![...document.fonts].some(f => f.family === "Inter" && f.status === "loaded"))
      throw Error("Missing pinned Inter font. Install web dependencies first.");
    for (const figure of document.querySelectorAll("figure")) {
      const box = figure.getBoundingClientRect();
      const bounds = [];
      for (const item of figure.querySelectorAll("h1,h2,h3,header span,header img,section strong,section span,.art,.caption span,.row strong,footer")) {
        const a = item.getBoundingClientRect();
        // Measure the text itself. Connector arrows extend past the numeric cell.
        const range = document.createRange();
        range.selectNodeContents(item);
        const text = range.getBoundingClientRect();
        if (a.x < box.x || a.y < box.y || a.right > box.right || a.bottom > box.bottom ||
            (text.width > 0 && (text.left < a.left - 2 || text.right > a.right + 2)))
          throw Error("Clipped element in " + figure.id + " " + item.textContent);
        for (const b of bounds) {
          if (a.x < b.right && b.x < a.right && a.y < b.bottom && b.y < a.bottom)
            throw Error("Overlap in " + figure.id + " " + item.textContent);
        }
        bounds.push(a);
      }
    }
  }, data);
  for (const target of targets) {
    const dest = path.join(output, target + ".png");
    const png = await page.locator("#" + target).screenshot({ omitBackground: true });
    if (write) fs.writeFileSync(dest, png);
    assert(png.equals(fs.readFileSync(dest)), "Stale " + target + " poster");
    console.log(target, data.revision, png.length);
  }
  assert.deepEqual(attempts, []);
  await page.close();
};
