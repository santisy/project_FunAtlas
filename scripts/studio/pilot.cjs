/* Exercise the real HTML through public buttons. Read the local replay log to check state.
   The driver never sets the game's seed, writes a save or scores player preferences. */
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const crypto = require("node:crypto");
const game = require("/game/tide.js");
globalThis.Tide = game;
const pair = require("/game/pair.js");
const live = process.argv[2] === "hosted";
const root = live
  ? "http://127.0.0.1:8866/"
  : "file:///game/FunAtlas-Playtest.html";
const report = { transport: live ? "OpenSSH loopback to Unix socket" : "file", cases: [], failures: [] };
const hash = (data) => crypto.createHash("sha256").update(data).digest("hex");

// Find a legal route to the next delivery. The result only exercises UI states.
function route(s) {
  const seen = new Set();
  function path(state) {
    const g = state.game;
    if (g.phase === "reward" || g.phase === "won") return [];
    if (g.phase === "lost") return null;
    const signature = [g.turn, g.wind, g.light, g.miles, g.hand, g.pile, g.discard].join("/");
    if (seen.has(signature)) return null;
    seen.add(signature);
    const plays = g.hand.map((_, i) => [i, game.preview(g, i)]).filter(([, delta]) => delta);
    const score = ([, d]) => (d.miles + 1.8 * d.light) / (0.1 - d.wind);
    plays.sort((a, b) => score(b) - score(a));
    const choices = plays.map(([i]) => "play:" + i);
    if (g.turn < 3) choices.push("end");
    for (const action of choices) {
      const result = path(pair.step(state, action));
      if (result) return [action, ...result];
    }
    return null;
  }
  return path(s);
}

async function run(browser, width, height, goal, choice) {
  const touch = width < 620;
  const context = await browser.newContext({
    viewport: { width, height },
    offline: !live,
    hasTouch: touch,
    acceptDownloads: true,
    serviceWorkers: "block",
    reducedMotion: "reduce",
  });
  const page = await context.newPage();
  page.setDefaultTimeout(4200);
  const row = {
    width,
    height,
    touch,
    target: goal,
    actions: 0,
    reloads: 0,
    unexpected: 0,
    issues: [],
    passed: false,
    shots: {},
  };
  report.cases.push(row);
  const handle = (p) => {
    p.on("pageerror", () => row.issues.push("Page exception"));
    p.on("console", (m) => {
      if (m.type() === "error") row.issues.push("Console error");
    });
  };
  handle(page);
  context.on("request", (r) => {
    if (
      ![root, root + "Tidepost.html", root + "FunAtlas-v0.2.html"].includes(r.url()) ||
      r.method() !== "GET"
    )
      row.unexpected++;
  });
  const q = (selector) => page.locator(selector);
  async function press(selector) {
    if (touch) await q(selector).tap();
    else await q(selector).click();
    row.actions++;
  }
  async function key(k) {
    await page.keyboard.press(k);
    row.actions++;
  }
  async function shot(name) {
    if (![1390, 390].includes(width)) return;
    const id = (touch ? "phone" : "desktop") + name;
    row.shots[id] = hash(
      await page.screenshot({ path: "/output/" + id + ".png", fullPage: true, animations: "disabled" }),
    );
  }
  const saved = () =>
    page.evaluate(() => JSON.parse(sessionStorage.getItem("funatlas.tidepost.preview.1")));
  async function reload() {
    const old = await saved();
    await page.reload();
    row.reloads++;
    assert.deepEqual(await saved(), old);
  }
  async function check() {
    const result = await page.evaluate(() => {
      const ids = [...document.querySelectorAll("[id]")].map((d) => d.id);
      const inputs = [...document.querySelectorAll("button,a,input")].filter(
        (n) => n.getBoundingClientRect().width > 0,
      );
      return {
        overflow: document.documentElement.scrollWidth > innerWidth + 1,
        unique: ids.length === new Set(ids).size,
        named: inputs.every(
          (x) => x.textContent.trim() || x.getAttribute("aria-label") || x.labels?.length > 0,
        ),
        storage: localStorage.length,
        frames: document.querySelectorAll("iframe,script[src],form[action],link[rel=stylesheet]").length,
      };
    });
    assert.deepEqual(result, { overflow: false, unique: true, named: true, storage: 0, frames: 0 });
  }
  async function compare(s) {
    assert.deepEqual(await saved(), pair.record(s, row.build));
    if (s.phase !== "play") return;
    const actual = await page.evaluate(() => ({
      card: Array.from(document.querySelectorAll("#cards button"), (n) => n.dataset.card),
      disabled: Array.from(document.querySelectorAll("#cards button"), (n) => n.disabled),
      wind: document.querySelectorAll("#wind-meter svg:not(.empty)").length,
      light: Number(document.getElementById("light").textContent),
      miles: Number(document.getElementById("miles").textContent),
      swap: !!document.getElementById("swap"),
      incoming: document.querySelector(".swap-box strong")?.textContent || null,
    }));
    const g = s.game;
    const offers = g.phase === "reward";
    const next = pair.nextCard(s);
    const incoming = next
      ? "Next · " + game.cards[next].title + " · " + game.cards[next].cost + " wind"
      : "Next · Face down";
    assert.deepEqual(actual, {
      card: offers ? g.offers : g.hand,
      disabled: offers ? g.offers.map(() => false) : g.hand.map((_, i) => !game.preview(g, i)),
      wind: g.wind,
      light: g.light,
      miles: g.miles,
      swap: pair.available(s),
      incoming: pair.available(s) ? incoming : null,
    });
    if (!offers) assert((await q("#track").getAttribute("max")) === String(game.ports[g.port].goal));
  }
  async function record() {
    const pending = page.waitForEvent("download");
    await press("#download");
    const file = await pending;
    assert.match(file.suggestedFilename(), /^Tidepost-\d+-(complete|incomplete)\.json$/);
    return JSON.parse(fs.readFileSync(await file.path(), "utf8"));
  }
  try {
    const response = await page.goto(root);
    if (live) {
      assert.equal(response.status(), 200);
      assert.equal((await response.allHeaders())["x-frame-options"], "DENY");
    }
    const body = await response.body();
    row.asset_sha256 = hash(body);
    await check();
    await shot("Home");
    await press("#rules");
    await check();
    await key("Escape");
    if (live && width === 1390) {
      const other = page.waitForEvent("popup");
      await press("#guide");
      const guide = await other;
      handle(guide);
      await guide.locator("#explore").waitFor();
      assert.equal(guide.url(), root + "FunAtlas-v0.2.html#guide");
      await guide.close();
      await press('a[href="Tidepost.html"]');
      await q("#cards .card").first().waitFor();
      await page.goBack();
      await q("#start").waitFor();
    }
    await press("#start");
    const initial = await saved();
    row.build = initial.build;
    assert.match(row.build, /^[0-9a-f]{64}$/);
    let s = pair.replay(initial, row.build);
    row.seed = s.seed;
    row.order = s.order;
    await compare(s);
    await check();
    await shot("Start");
    await press("#deck");
    await key("Escape");
    await press("#stop");
    await press('#popup [data-cmd="cancel"]');
    await press("#swap");
    await check();
    await shot("Swap");
    await press("#cancel");
    await compare(s);
    const trace = [];
    const isWin = goal === "win";
    for (let leg = 0; leg < 2; leg++) {
      const go = async (action) => {
        const next = pair.step(s, action);
        assert.notEqual(next, s);
        if (action.startsWith("swap:")) {
          if (!touch && s.game.port === 0) await key("s");
          else await press("#swap");
          await press('[data-swap="' + action.at(-1) + '"]');
        } else if (action === "end") {
          if (!touch) await key("e");
          else await press("#end");
          if (await q("#popup").isVisible()) await press("#confirm-end");
        } else if (!touch && s.history.length % 2 === 0) {
          await key(String(Number(action.at(-1)) + 1));
        } else {
          await press('[data-action="' + action + '"]');
        }
        s = next;
        await compare(s);
        if (leg === 0) trace.push(action);
      };
      const swapFirst = width % 4;
      await compare(s);
      if (leg === 0) {
        await go("swap:" + swapFirst);
        await reload();
        await compare(s);
        assert(await q(".swapped").isVisible());
        if (isWin) {
          for (let port = 0; port < 3; port++) {
            const actions = route(s);
            assert(actions, "No completion path for the assigned seed");
            for (const action of actions) await go(action);
            await check();
            if (port < 2) {
              await reload();
              assert.equal(s.game.phase, "reward");
              await go("take:" + port);
              assert(pair.available(s));
              await check();
              if (port === 1) await go("swap:3");
            }
          }
        } else {
          for (let turn = 0; turn < 3; turn++) await go("end");
        }
      } else {
        for (const action of trace) await go(action);
      }
      assert.equal(s.phase, "rate");
      assert.equal(s.game.phase, isWin ? "won" : "lost");
      await reload();
      await check();
      if (leg === 0) {
        await shot("Rating");
        await press('[name="agency"][value="4"]');
        await press('[name="enjoyment"][value="3"]');
      }
      await press("#continue");
      s = pair.step(s, leg === 0 ? "rate:4:3" : "rate:0:0");
      await compare(s);
      await reload();
      if (leg === 0) {
        await press("#begin");
        s = pair.step(s, "begin");
        assert.deepEqual(s.game, game.create(row.seed));
      }
    }
    assert.equal(s.phase, "vote");
    assert.equal(await q(".records").count(), 0);
    await press("#reveal");
    assert(await q("#ballot").isVisible());
    await press('[name="preference"][value="' + choice + '"]');
    await press("#reveal");
    s = pair.step(s, "vote:" + choice);
    await reload();
    await check();
    await shot("Reveal");
    assert.deepEqual(await record(), pair.report(s, row.build));
    row.paired_export = true;
    row.commands_per_voyage = trace.length;
    row.delivery_end = s.game.phase;
    await press("#reset");
    await press('#popup [data-cmd="cancel"]');
    await press("#reset");
    await press('[data-cmd="erase"]');
    assert.equal(await saved(), null);
    await press("#start");
    await press("#stop");
    await press('[data-exit="display"]');
    await reload();
    const incomplete = await record();
    assert.equal(incomplete.result, "incomplete");
    assert.equal(incomplete.exit, "display");
    assert.equal(incomplete.preference, null);
    row.incomplete_excluded = true;
    assert.equal(row.unexpected, 0);
    assert.deepEqual(row.issues, []);
    row.passed = true;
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
    for (const config of [
      [1390, 945, "win", "first"],
      [860, 760, "loss", "unsure"],
      [390, 844, "win", "tie"],
      [320, 660, "loss", "second"],
      [1190, 715, "win", "tie"],
    ]) {
      try {
        await run(browser, ...config);
      } catch (e) {
        report.failures.push({
          width: config[0],
          reason: e.name,
          source: String(e.stack)
            .split("\n")
            .find((l) => l.includes("pilot.cjs"))
            ?.trim(),
        });
      }
    }
    report.passed = report.failures.length === 0 && report.cases.every((c) => c.passed);
    fs.writeFileSync("/output/pilot.json", JSON.stringify(report, null, 2) + "\n");
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e.name);
  process.exitCode = 1;
});
