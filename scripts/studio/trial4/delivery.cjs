/* Measure a local Sky Post startup from a new tab, with no access to a user's browser profile. */
"use strict";
const { chromium } = require("playwright");
const { createHash } = require("node:crypto");
const assert = require("node:assert/strict");
const port = Number(process.argv[2]);
assert.ok(Number.isInteger(port) && port >= 1024 && port <= 65535, "Supply the local workbench port");
const origin = "http://127.0.0.1:" + port + "/";
const scenarios = [
  { downMbps: 10, latencyMs: 100, width: 1366, height: 768 },
  { downMbps: 3, latencyMs: 160, width: 390, height: 790 },
];
const repetitions = 3;
const hash = (bytes) => createHash("sha256").update(bytes).digest("hex");
const art = /^\/art\/(sky|cards|ship)-[a-f0-9]{16}\.webp$/;

async function visit(context, profile, warm) {
  const page = await context.newPage();
  const session = await context.newCDPSession(page);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("requestfailed", (e) => errors.push(e.failure().errorText));
  page.on("request", (r) => {
    const url = new URL(r.url());
    if (url.protocol === "data:") return;
    if (
      r.method() !== "GET" ||
      url.origin !== new URL(origin).origin ||
      (url.pathname !== "/" && !art.test(url.pathname))
    )
      errors.push("Unexpected browser request");
  });
  await session.send("Network.enable");
  await session.send("Network.emulateNetworkConditionsByRule", {
    matchedNetworkConditions: [
      {
        urlPattern: "",
        latency: profile.latencyMs,
        downloadThroughput: profile.downMbps * 125000,
        uploadThroughput: 125000,
      },
    ],
  });
  const response = await page.goto(origin, { waitUntil: "load", timeout: 30000 });
  assert.equal(response.status(), 200);
  assert.equal(response.headers()["content-encoding"], "gzip");
  assert.match(response.headers()["cache-control"], /no-store/);
  await page.waitForSelector('body[data-guide="1"] #next:visible', { timeout: 5000 });
  const result = await page.evaluate(async () => {
    await document.fonts.ready;
    await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)));
    const [root] = performance.getEntriesByType("navigation");
    return {
      guideMs: Math.round(performance.now()),
      domMs: Math.round(root.domContentLoadedEventEnd),
      loadMs: Math.round(root.loadEventEnd),
      htmlBytes: root.encodedBodySize,
      decodedBytes: root.decodedBodySize,
      rootTransferred: root.transferSize,
      assets: performance
        .getEntriesByType("resource")
        .filter((r) => r.name.includes("/art/"))
        .map((r) => ({
          path: new URL(r.name).pathname,
          transferred: r.transferSize,
          bytes: r.decodedBodySize,
        }))
        .sort((a, b) => a.path.localeCompare(b.path)),
    };
  });
  assert.ok(result.htmlBytes > 0 && result.decodedBytes > result.htmlBytes);
  assert.equal(new Set(result.assets.map((r) => r.path)).size, 3);
  assert.ok(result.assets.every((r) => art.test(r.path) && r.bytes > 0 && (r.transferred === 0) === warm));
  const mark = performance.now();
  await page.click("#next");
  await page.waitForSelector('body[data-guide="2"]', { timeout: 2000 });
  result.firstClickMs = Math.round(performance.now() - mark);
  result.bodySHA256 = hash(await response.body());
  await page.close();
  assert.deepEqual(errors, []);
  return result;
}

async function measure() {
  const browser = await chromium.launch();
  try {
    const runs = [];
    for (const profile of scenarios) {
      const { width, height } = profile;
      const samples = [];
      for (let i = 0; i < repetitions; i++) {
        const context = await browser.newContext({ viewport: { width, height }, serviceWorkers: "block" });
        try {
          samples.push({
            cold: await visit(context, profile, false),
            warm: await visit(context, profile, true),
          });
        } finally {
          await context.close();
        }
      }
      runs.push({ profile, samples });
    }
    const hashes = runs.flatMap((r) => r.samples.flatMap((s) => [s.cold.bodySHA256, s.warm.bodySHA256]));
    assert.equal(new Set(hashes).size, 1);
    console.log(
      JSON.stringify({ engine: "chromium", version: browser.version(), repetitions, runs }, null, 2),
    );
  } finally {
    await browser.close();
  }
}
measure().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
