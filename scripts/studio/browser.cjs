/* External compatibility checks. Only the browser loads the candidate's code. */
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const fs = require("node:fs");

const screens = [
  { width: 1300, height: 870, input: "mouse", seed: 733, key: "desktop" },
  { width: 390, height: 844, input: "touch", seed: 733, key: "phone" },
  { width: 320, height: 640, input: "touch", seed: 712, key: "compact" },
  { width: 1024, height: 720, input: "keyboard", seed: 0, key: "keys" },
  { width: 824, height: 420, input: "mouse", seed: 4294967295, key: "wide" },
];
const report = { cases: [], failures: [] };
const hash = (data) => crypto.createHash("sha256").update(data).digest("hex");

async function visible(page) {
  return await page.evaluate(() => {
    const text = (id) => document.getElementById(id).textContent.trim();
    const ids = [...document.querySelectorAll("[id]")].map((el) => el.id);
    if (ids.length !== new Set(ids).size) throw new Error("Duplicate element ID");
    if (document.documentElement.scrollWidth > innerWidth + 1)
      throw new Error("Horizontal overflow");
    const cards = [...document.querySelectorAll("#cards .card")].map((card) => {
      const { width, height, x } = card.getBoundingClientRect();
      if (
        !card.checkVisibility({ opacityProperty: true, visibilityProperty: true }) ||
        width < 40 ||
        height < 40 ||
        x < -1 ||
        x + width > innerWidth + 1 ||
        card.scrollWidth > card.clientWidth + 1
      )
        throw new Error("Clipped or hidden card");
      const title = card.querySelector(".name").textContent;
      if (!title || !card.getAttribute("aria-label") || !card.querySelector(".copy").innerText)
        throw new Error("Card label missing");
      return { key: card.dataset.card, action: card.dataset.action, disabled: card.disabled };
    });
    return {
      cards,
      port: text("port"),
      turn: text("turn"),
      wind: document.getElementById("wind-meter").getAttribute("aria-label"),
      light: Number(text("light")),
      miles: Number(text("miles")),
      count: Number(text("deck-count")),
      status: text("caption"),
      draw: text("counts"),
      over: !document.getElementById("results").hidden,
    };
  });
}

async function exercise(browser, config) {
  const { width, height, input, seed, key } = config;
  const context = await browser.newContext({
    viewport: { width, height },
    hasTouch: input === "touch",
    serviceWorkers: "block",
    offline: true,
    reducedMotion: "reduce",
    acceptDownloads: false,
  });
  const page = await context.newPage();
  page.setDefaultTimeout(3200);
  let crashed = false;
  const trace = [];
  const issues = [];
  const record = { ...config, trace, issues, passed: false };
  report.cases.push(record);
  const code = (issue) => issues.push(issue);
  page.on("pageerror", () => code("uncaught exception"));
  page.on("console", (msg) => {
    if (msg.type() === "error") code("console error");
  });
  page.on("crash", () => {
    crashed = true;
  });
  page.on("requestfailed", () => code("resource failure"));
  page.on("popup", (popup) => {
    code("unexpected popup");
    void popup.close();
  });
  page.on("download", () => code("unexpected download"));
  const root = "file:///game/";
  await page.route("**/*", async (route) => {
    const url = route.request().url();
    if (url.startsWith(root) || url.startsWith("data:")) return route.continue();
    code("unexpected network request");
    return route.abort();
  });
  async function press(selector, shortcut) {
    const button = page.locator(selector);
    await button.waitFor({ state: "visible" });
    assert(await button.isEnabled(), "Control must be enabled");
    if (input === "touch") await button.tap();
    else if (input === "keyboard") {
      if (shortcut) await page.keyboard.press(shortcut);
      else {
        await button.focus();
        await page.keyboard.press("Enter");
      }
    } else await button.click();
    trace.push(selector);
  }
  async function image(name) {
    const data = await page.screenshot({
      path: "/output/" + name + ".png",
      fullPage: true,
      animations: "disabled",
    });
    assert(data.length > 15000, "Suspiciously sparse rendering");
    (record.screenshots ||= {})[name] = hash(data);
  }
  async function resume() {
    const before = await visible(page);
    await page.reload({ waitUntil: "load" });
    assert.deepEqual(await visible(page), before, "Reload changed visible state");
    trace.push("reload");
  }
  try {
    await page.goto(root + "index.html?seed=" + seed);
    const start = await visible(page);
    assert.equal(start.cards.length, 4);
    assert.equal(start.miles, 0);
    assert.equal(start.count, 10);
    assert.equal(start.port, "Wren Cove");
    await image(key);
    for (const id of ["rules", "deck", "new"]) {
      await press("#" + id);
      assert(await page.locator("dialog[open]").isVisible());
      await page.keyboard.press("2");
      await page.keyboard.press("e");
      await page.keyboard.press("Escape");
      assert.deepEqual(await visible(page), start, "Dialog leaked a shortcut");
    }
    // Check the final-turn guard, loss, replay and seed replacement.
    for (let i = 0; i < 3; i++) await press("#end", "e");
    await press("#resume");
    assert.equal((await visible(page)).turn, "3 / 3");
    await press("#end", "e");
    await press("#confirm-end");
    assert((await visible(page)).over);
    await resume();
    await press("#again");
    assert.deepEqual(await visible(page), start);
    await press("#new");
    await press("#fresh");
    assert.notEqual(await page.locator("#voyage").innerText(), "Voyage No. " + seed);
    // A fresh context is needed for the original seed after a new voyage.
    await page.goto(root + "index.html?seed=" + (seed === 0 ? 1 : 0));
    assert.equal((await visible(page)).miles, 0);
    // Preserve one fixed seed per case by using the initial load in a fresh tab.
    const first = await page.context().newPage();
    try {
      await first.goto(root + "index.html?seed=" + seed);
      assert.deepEqual(await visible(first), start);
    } finally {
      await first.close();
    }
    // Use a predeclared, known seed on the main tab for the full route.
    const routeSeed = { desktop: 715, phone: 712, compact: 734, keys: 733, wide: 746 }[key];
    await page.goto(root + "index.html?seed=" + routeSeed);
    const routeStart = await visible(page);
    let current = routeStart;
    let disabledSeen = false;
    let rewards = 0;
    let sailed = 0;
    for (let i = 0; i < 70 && !current.over; i++) {
      const drafting = current.cards[0]?.action.startsWith("take:");
      let move;
      if (drafting) {
        if (key === "desktop" && !rewards) await image("bonus");
        await resume();
        assert.equal(current.cards.length, 3);
        rewards++;
        move = current.cards[0];
      } else {
        if (!disabledSeen && current.cards.some((c) => c.disabled)) {
          const c = current.cards.find((c) => c.disabled);
          await page.keyboard.press(String(Number(c.action.split(":")[1]) + 1));
          assert.deepEqual(await visible(page), current, "Disabled key spent a resource");
          disabledSeen = true;
        }
        const preference =
          current.light > 0
            ? ["moon", "chart", "firefly", "wing", "sail", "river", "breeze", "lens", "glow", "jar"]
            : [
                "firefly",
                "jar",
                "lens",
                "glow",
                "wing",
                "sail",
                "river",
                "breeze",
                "moon",
                "chart",
              ];
        const options = current.cards.filter((c) => !c.disabled);
        move = preference.map((k) => options.find((c) => c.key === k)).find(Boolean) || options[0];
      }
      if (move) {
        const slot = Number(move.action.split(":")[1]);
        await press(`[data-action="${move.action}"]`, String(slot + 1));
        if (!drafting) sailed++;
      } else await press("#end", "e");
      const next = await visible(page);
      assert.notDeepEqual(current, next, "A legal input did nothing");
      assert(next.miles >= 0 && next.light >= 0 && parseInt(next.wind, 10) >= 0);
      if (drafting) {
        assert.equal(next.light, 0);
        assert.equal(next.count, current.count + 1);
        assert.equal(next.turn, "1 / 3");
        assert.notEqual(next.port, current.port);
      }
      if (i === 1 || drafting) await resume();
      current = next;
    }
    assert(current.over, "No terminal screen");
    await resume();
    record.journey = {
      routeSeed,
      rewards,
      sailed,
      disabledSeen,
      completed: current.status === "All letters delivered",
    };
    if (key === "desktop") await image("finish");
    await press("#again");
    assert.deepEqual(await visible(page), routeStart);
    assert(!crashed && !issues.length, "Browser error");
    record.passed = true;
  } finally {
    await context.close();
  }
}

(async () => {
  const browser = await chromium.launch({
    args: ["--disable-gpu", "--disable-webgl", "--disable-background-networking"],
  });
  try {
    report.browser = browser.version();
    const session = await browser.newBrowserCDPSession();
    const { gpu } = await session.send("SystemInfo.getInfo");
    report.gpu = Object.fromEntries(
      ["gpu_compositing", "rasterization", "webgl", "vulkan"].map((k) => [k, gpu.featureStatus[k]]),
    );
    assert.equal(report.gpu.gpu_compositing, "disabled_software");
    assert.equal(report.gpu.rasterization, "disabled_software");
    for (const config of screens) {
      try {
        await exercise(browser, config);
      } catch (error) {
        const line = String(error.stack || error).split("\n");
        report.failures.push({
          key: config.key,
          reason: line[0].slice(0, 180),
          at: line.find((l) => l.includes("browser.cjs"))?.trim(),
        });
      }
    }
    if (!report.cases.some((c) => c.journey?.completed))
      report.failures.push({ reason: "No complete delivery path verified" });
    if (!report.cases.some((c) => c.journey?.disabledSeen))
      report.failures.push({ reason: "Missing blocked-cost coverage" });
    report.passed =
      !report.failures.length &&
      report.cases.length === screens.length &&
      report.cases.every((c) => c.passed);
    fs.writeFileSync("/output/report.json", JSON.stringify(report, null, 2) + "\n", { flag: "wx" });
    console.log(JSON.stringify({ passed: report.passed, failures: report.failures }));
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e.message);
  process.exitCode = 1;
});
