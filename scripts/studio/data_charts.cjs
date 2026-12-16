/* Render the GitHub charts locally and reject clipped or overlapping labels. */
const assert = require("node:assert/strict");
const { pathToFileURL } = require("node:url");
const path = require("node:path");
const { chromium } = require("playwright");
const posters = require("./posters.cjs");

const charts = ["review-pipeline", "review-coverage", "review-depth", "publication", "data/personal-actions"];

async function check() {
  const browser = await chromium.launch({ args: ["--disable-gpu", "--disable-webgl"] });
  try {
    await posters(browser, process.argv.includes("--write"));
    const page = await browser.newPage({ viewport: { width: 960, height: 880 } });
    const attempts = [];
    await page.route(/^https?:/, route => {
      attempts.push(route.request().resourceType());
      return route.abort();
    });
    for (const name of charts) {
      const file = path.join(__dirname, "../../docs/v05", name + ".svg");
      await page.goto(pathToFileURL(file).href);
      const report = await page.evaluate(async () => {
        await document.fonts.ready;
        // Compare in viewport coordinates so translated groups count at their painted position.
        const box = document.documentElement.getBoundingClientRect();
        const labels = [...document.querySelectorAll("text")];
        const errors = [];
        const bounds = labels.map(label => label.getBoundingClientRect());
        for (const [i, a] of bounds.entries()) {
          if (a.x < box.x || a.y < box.y || a.x + a.width > box.x + box.width ||
              a.y + a.height > box.y + box.height) {
            errors.push("Clipped: " + labels[i].textContent);
          }
          for (let j = 0; j < i; j++) {
            const b = bounds[j];
            if (a.x < b.x + b.width && a.x + a.width > b.x &&
                a.y < b.y + b.height && a.y + a.height > b.y) {
              errors.push("Overlap: " + labels[i].textContent + " / " + labels[j].textContent);
            }
          }
        }
        return { count: labels.length, errors };
      });
      assert(report.count > 0, name);
      assert.deepEqual(report.errors, [], name + "\n" + report.errors.join("\n"));
      console.log(name, report.count, "visible labels");
    }
    assert.deepEqual(attempts, []);
  } finally {
    await browser.close();
  }
}

check().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
