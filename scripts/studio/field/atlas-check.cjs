/* Interact with the exported file in a clean browser context with no network. */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { createHash } = require("node:crypto");
const { gunzipSync } = require("node:zlib");
const { chromium, webkit } = require("playwright");
const [file, out, engine = "chromium", mode = "release"] = process.argv.slice(2);
const profiles = [
  [1440, 950],
  [1024, 768],
  [390, 844],
  [320, 698],
];

function documentDepth({ games, evidence }) {
  const byApp = new Map(
    games.map((g) => [g.app, { players: new Set(), reviews: new Set(), topics: new Set() }]),
  );
  for (const row of evidence) {
    const entry = byApp.get(row.app);
    if (row.source === "review" || row.source === "discussion") entry.players.add(row.digest);
    if (row.source !== "review") continue;
    entry.reviews.add(row.digest);
    for (const topic of row.topics) entry.topics.add(topic);
  }
  for (const g of games) {
    const entry = byApp.get(g.app);
    assert.equal(g.player_documents, entry.players.size);
    assert.equal(g.review_documents, entry.reviews.size);
    assert.equal(g.review_topics, entry.topics.size);
  }
  const groups = ["deckbuilder", "puzzle", "management", "idle", "arcade", "tabletop"];
  return groups.map((group) => {
    const titles = games.filter((g) => g.genre === group);
    return {
      group,
      several: titles.filter((g) => g.player_documents >= 3).length,
      broad: titles.filter((g) => g.review_documents >= 10 && g.review_topics >= 3).length,
    };
  });
}

async function assessments(page, snapshot) {
  const readings = new Map(snapshot.views.map((view) => [view.assessment?.id, view.assessment]));
  const counts = { agreed: 0, disputed: 0 };
  if (mode === "preview" && readings.has(undefined)) return counts;
  assert.equal(readings.size, snapshot.views.length);
  const n = snapshot.views.length + snapshot.timeline.length;
  for (let i = 0; i < n; i++) {
    assert.equal(await page.innerText("#position"), `${i + 1} / ${n}`);
    const panel = page.locator("#case .assessment");
    if (await panel.count()) {
      const id = await panel.getAttribute("data-panel");
      const assessment = readings.get(id);
      assert.ok(assessment);
      readings.delete(id);
      const status = assessment.masked_pass ? "agreed" : "disputed";
      counts[status]++;
      assert.equal(await panel.getAttribute("data-verdict"), status);
      assert.ok((await panel.innerText()).includes(assessment.rationale));
    }
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await page.locator("#next").evaluate((button) => button.click());
  }
  assert.equal(readings.size, 0);
  return counts;
}

async function checkBatch(page, extra, batch, screenshot) {
  const section = extra[batch];
  const evidence = extra.evidence.filter((r) => batch === "both" || r.batch === batch);
  const switcher = page.locator(`[data-batch="${batch}"]`);
  await switcher.click();
  assert.equal(await switcher.getAttribute("aria-pressed"), "true");
  assert.equal(await page.isVisible("#extraPolicy"), batch === "first");
  assert.ok((await page.innerText("#extraHash")).includes(section.revision));
  await page.locator("#supplement").evaluate((el) => el.scrollIntoView({ block: "start" }));
  await screenshot(`update-${batch}`);
  const games = page.locator("#extraGames > details");
  const titles = await games.count();
  const qualified = await page.locator('#extraGames > [data-qualified="true"]').count();
  for (const [group, scores] of Object.entries({ ...section.groups, "": section.all })) {
    await page.selectOption("#extraGroup", group);
    if (batch === "first") {
      for (const method of ["overlap", "gap", "popularity", ""]) {
        await page.selectOption("#extraPolicy", method);
        const target = method === "overlap" ? scores.overlap : scores[method || "union"].games;
        assert.equal(await games.count(), target);
        if (method && method !== "overlap") {
          const label = await page.innerText(`#extraOutcome [data-policy="${method}"] strong`);
          assert.ok(label.startsWith(`${scores[method].qualifies} of ${target} `));
        }
      }
    } else {
      assert.equal(await games.count(), scores.games);
      assert.equal(await page.locator('#extraGames > [data-qualified="true"]').count(), scores.qualifies);
      assert.ok((await page.innerText("#extraFound")).startsWith(scores.reviews.toLocaleString("en-US") + " "));
      const kept = await page.innerText('#extraOutcome [data-policy="screen"] strong');
      const number = (value) => value.toLocaleString("en-US");
      assert.equal(kept, `${number(scores.reviews)} of ${number(scores.proposed)} kept`);
    }
    const apps = await games.evaluateAll((items) => items.map((item) => Number(item.dataset.app)));
    assert.deepEqual(apps.sort(), section.cases.filter((r) => !group || r.genre === group).map((r) => r.app).sort());
  }
  await games.evaluateAll((items) => { for (const item of items) item.open = true; });
  const notes = page.locator("#extraGames .note");
  await page.waitForFunction(
    (n) => document.querySelectorAll("#extraGames .note").length === n,
    evidence.length,
  );
  const ids = await notes.evaluateAll((rows) => rows.map((r) => r.dataset.key));
  assert.deepEqual(ids.sort(), evidence.map((r) => r.key).sort());
  const row = evidence[0];
  await page.fill("#extraQuery", row.key);
  await page.waitForSelector("#extraGames .note");
  assert.equal(await notes.count(), 1);
  assert.ok((await notes.innerText()).includes(row.statement));
  await page.locator("#extraGames .note summary").click();
  const content = await notes.innerText();
  assert.ok(content.includes(row.digest));
  assert.ok(content.includes("round " + (row.batch === "first" ? 1 : 2)));
  if (batch === "both") {
    await screenshot("added-note");
    await page.locator("#extraGames details[open] > button").click();
    assert.equal(await page.inputValue("#query"), String(row.app));
    await page.locator("#detail > button", { hasText: "optional update" }).click();
    assert.equal(await page.inputValue("#extraQuery"), String(row.app));
  }
  await page.fill("#extraQuery", "no possible game z9w8q7");
  assert.equal(await notes.count(), 0);
  await page.click("#clearExtra");
  assert.equal(await games.count(), titles);
  return { titles, reviews: ids.length, qualified };
}

async function checkUpdate(page, snapshot, screenshot) {
  const extra = snapshot.additions;
  if (!extra && mode === "preview") return null;
  const base = new Set(snapshot.evidence.map((n) => n.key));
  assert.equal(base.size, snapshot.evidence.length);
  assert.ok(extra.evidence.every((n) => !base.has(n.key) && n.screening.stage === "backfill"));
  assert.equal(new Set(extra.evidence.map((r) => r.key)).size, extra.evidence.length);
  await page.click("#openUpdate");
  const results = {};
  for (const batch of ["both", "first", "second"]) {
    results[batch] = await checkBatch(page, extra, batch, screenshot);
  }
  assert.equal(extra.both.revision, extra.second.revision);
  assert.equal(new Set([snapshot.revision, extra.first.revision, extra.second.revision]).size, 3);
  assert.equal(results.both.reviews, results.first.reviews + results.second.reviews);
  assert.equal(results.both.qualified, results.first.qualified + results.second.qualified);
  await page.click("#openUpdate");
  assert.ok(await page.isHidden("#addedPanel"));
  return results;
}

async function exercise(browser, width, height, snapshot, depth) {
  const { expansion: allocation, flow, byGroup, costs } = snapshot.quality;
  const context = await browser.newContext({
    viewport: { width, height },
    offline: true,
    reducedMotion: "reduce",
  });
  const page = await context.newPage();
  const issues = [];
  page.on("pageerror", (error) => issues.push(error.message));
  page.on("console", (e) => {
    if (e.type() === "error") issues.push(e.text().slice(0, 200));
  });
  page.on("request", (request) => {
    if (!["data:", "file:"].includes(new URL(request.url()).protocol))
      issues.push("Unexpected external request");
  });
  page.setDefaultTimeout(9000);
  const start = Date.now();
  await page.goto(pathToFileURL(path.resolve(file)).href);
  await page.waitForSelector("#coverage:visible");
  const elapsed = Date.now() - start;
  const revision = await page.locator("#revision").getAttribute("data-revision");
  assert.match(revision, /^[0-9a-f]{64}$/);
  const screenshot = async (id) => {
    const box = await page.evaluate(() => [document.documentElement.scrollWidth, innerWidth]);
    assert.ok(box[0] <= box[1] + 1, `${id} ${box.join("/")}`);
    const clipped = await page.locator(".filters select:visible").evaluateAll((items) =>
      items
        .filter((item) => {
          const caption = item.previousElementSibling;
          return (
            !caption ||
            caption.textContent !== item.selectedOptions[0].text ||
            caption.scrollWidth > caption.clientWidth + 1 ||
            caption.scrollHeight > caption.clientHeight + 1
          );
        })
        .map((item) => item.id),
    );
    assert.deepEqual(clipped, [], "Clipped or stale active filters in " + id);
    // Playwright injects an inline "body {}" for WebKit screenshots. Keep the strict CSP
    // and check WebKit layout using the same measurements, without that injection.
    if (engine === "chromium")
      await page.screenshot({
        caret: "initial",
        path: path.join(out, `${engine}-${width}-${id}.png`),
      });
  };
  const go = (id) => page.locator(`[data-page="${id}"]`).click();
  assert.equal(await page.isVisible("#preview"), mode === "preview");
  assert.equal(await page.locator("#chart button").count(), 6);
  await screenshot("coverage");
  const additions = await checkUpdate(page, snapshot, screenshot);
  await page.locator(".map").evaluate((el) => el.scrollIntoView({ block: "start" }));
  await screenshot("mechanics");
  assert.equal(await page.locator("#mapRows button").count(), 36);
  await page.click("#mapMore");
  const mechanicCells = await page.locator("#mapRows button").count();
  assert.equal(mechanicCells, 120);
  for (const source of ["players", "announcement", "wiki", "discussion", "review", "store"]) {
    await page.selectOption("#mapSource", source);
    const rows = page.locator("#mapRows button");
    assert.equal(await rows.count(), mechanicCells);
    assert.ok(
      await rows.evaluateAll((buttons) =>
        buttons.every(
          (b) =>
            b.disabled === (Number(b.dataset.games) === 0) &&
            Number(b.querySelector("b").textContent.replaceAll(",", "")) === Number(b.dataset.games),
        ),
      ),
    );
    const cell = page.locator("#mapRows button:enabled").first();
    const { group, topic, games } = await cell.evaluate((b) => ({ ...b.dataset }));
    await cell.click();
    assert.equal(await page.inputValue("#group"), group);
    assert.equal(await page.inputValue("#topic"), topic);
    assert.equal(await page.inputValue("#source"), source);
    assert.equal((await page.innerText("#found")).split(" ")[0].replaceAll(",", ""), games);
    await go("coverage");
  }
  await page.click("#mapMore");
  assert.equal(await page.locator("#mapRows button").count(), 36);
  await page.selectOption("#measure", "detail");
  const conditions = page.locator("#chart button:enabled").first();
  const total = (await conditions.locator(".value").innerText()).split("/")[0].trim();
  await conditions.click();
  assert.equal(await page.inputValue("#source"), "detail");
  assert.equal((await page.innerText("#found")).split(" ")[0], total);
  assert.ok(
    await page.locator("#detail article.note").evaluateAll(
      (rows) =>
        rows.length &&
        rows.every((row) => {
          const fields = Array.from(row.querySelectorAll(":scope > dl dt"), (n) => n.textContent);
          return fields.includes("When") && fields.includes("Response");
        }),
    ),
  );
  await screenshot("conditions");
  await go("coverage");
  await page.selectOption("#measure", "recent");
  const recent = page.locator("#chart button").first();
  const expected = await recent.locator(".value").innerText();
  await recent.click();
  const sourceYear = await page.inputValue("#year");
  assert.equal(sourceYear, "2026");
  assert.equal(await page.inputValue("#source"), "players");
  assert.equal(await page.inputValue("#sort"), "recent");
  assert.equal((await page.innerText("#found")).split(" ")[0], expected.split("/")[0].trim());
  const dates = page.locator("#detail article.note .tags span:nth-child(2)");
  assert.ok((await dates.count()) > 0);
  for (const d of await dates.allInnerTexts()) assert.ok(d.startsWith(sourceYear + "-"));
  await screenshot("recent");
  await page.selectOption("#source", "store");
  assert.equal(await page.locator("#list .game").count(), 0);
  assert.ok((await page.innerText("#dates")).includes("no publication date"));
  await page.click("#reset");
  assert.equal(await page.inputValue("#year"), "");
  assert.equal(await page.inputValue("#sort"), "relevance");
  await go("coverage");
  let depthChecks = 0;
  for (const metric of ["several", "broad"]) {
    await page.selectOption("#measure", metric);
    for (const [index, row] of depth.entries()) {
      const bar = page.locator("#chart button").nth(index);
      const expected = row[metric].toLocaleString("en-US");
      assert.equal((await bar.locator(".value").innerText()).split(/[\s/]/)[0], expected);
      assert.equal(await bar.isEnabled(), row[metric] > 0);
      if (row[metric]) {
        await bar.click();
        assert.equal(await page.inputValue("#group"), row.group);
        assert.equal(await page.inputValue("#depth"), metric);
        assert.equal((await page.innerText("#found")).split(" ")[0], expected);
        await go("coverage");
      }
      depthChecks++;
    }
  }
  for (const measure of ["both", "dev", "wiki", "deep", "loop", "empty", "player"]) {
    await page.selectOption("#measure", measure);
    assert.equal(await page.locator("#chart rect").count(), 12);
  }
  await page.locator("#chart button").last().click();
  assert.equal(await page.inputValue("#group"), "tabletop");
  assert.equal(await page.inputValue("#depth"), "player");
  assert.ok(await page.isVisible("#detail .note"));
  await go("coverage");
  const secondReadings = await assessments(page, snapshot);
  await page.click("#next");
  await page.click("#prev");
  await page.click("#case button");
  if (secondReadings.disputed) {
    const panel = page.locator("#detail .assessment");
    assert.equal(await panel.getAttribute("data-panel"), snapshot.views[0].assessment.id);
  }
  assert.equal(await page.locator("#detail .note").count(), 2);
  await page.locator("#detail .note summary").first().click();
  assert.ok(await page.locator("#detail .note dd").first().innerText());
  await screenshot("pair");
  await page.click("#reset");
  for (const [filter, n] of Object.entries(secondReadings)) {
    if (!n) continue;
    await page.selectOption("#depth", filter);
    const first = page.locator("#detail .thread details[open] .assessment");
    assert.equal(await first.getAttribute("data-verdict"), filter);
    const id = await first.getAttribute("data-panel");
    await page.click("#detail .thread details[open] button");
    assert.equal(await page.locator("#detail > .assessment").getAttribute("data-panel"), id);
    await page.click("#reset");
  }
  const sources = [];
  for (const type of ["players", "discussion", "announcement", "wiki", "store", "review"]) {
    await page.selectOption("#source", type);
    const cls = await page.locator("#detail .note .tag").first().getAttribute("class");
    assert.ok(cls.includes(type) || (type === "players" && /(review|discussion)/.test(cls)));
    if (type === "wiki") assert.equal(await page.locator(".note .credit").first().locator("a").count(), 3);
    sources.push(type);
  }
  await page.click("#reset");
  await page.selectOption("#depth", "empty");
  assert.equal(await page.locator("#detail .note").count(), 0);
  assert.ok((await page.locator("#detail").innerText()).includes("Catalog only"));
  await page.click("#reset");
  await page.fill("#query", "<img src=x onerror=alert(1)>");
  await page.waitForSelector("#detail .text");
  assert.equal(await page.locator("#detail img").count(), 0);
  assert.equal(await page.locator("button.game").count(), 0);
  await page.fill("#query", "646570");
  await page.waitForFunction(() => document.querySelector("#detail h2")?.textContent === "Slay the Spire");
  await page.locator("#detail .note summary").first().click();
  await page.locator("#detail").scrollIntoViewIfNeeded();
  await screenshot("detail");
  await page.click("#reset");
  await page.selectOption("#topic", "draw");
  await screenshot("active-mechanic");
  await page.click("#more");
  assert.ok((await page.locator("button.game").count()) > 26);
  await page.locator("button.game").nth(2).click();
  assert.equal(
    await page.locator("button.game[aria-current=true] b").innerText(),
    await page.locator("#detail h2").innerText(),
  );
  await go("methods");
  if (mode !== "preview") assert.equal(await page.locator("#checks .step").count(), 4);
  await screenshot("methods");
  let screeningScopes = 0;
  if (mode !== "preview" || flow) {
    await page.locator("#flow").scrollIntoViewIfNeeded();
    await screenshot("screening");
    for (const group of ["all", "deckbuilder", "puzzle", "management", "idle", "arcade", "tabletop"]) {
      await page.selectOption("#flowGroup", group);
      const cost = (group === "all" ? costs.total : byGroup[group]).toFixed(2);
      for (const source of ["all", "review", "announcement", "discussion"]) {
        await page.selectOption("#flowSource", source);
        const counts = flow[group][source];
        const values = [
          "sampled",
          "proposed",
          "aligned",
          "supported",
          "fields",
          "admission",
          "precision",
          "passed",
          "published",
        ].map((k) => counts[k]);
        const actual = await page
          .locator("#flowRows tr")
          .evaluateAll((rows) => rows.map((r) => [...r.querySelectorAll("td")].map((n) => n.textContent)));
        assert.deepEqual(
          actual,
          values.map((v, i) => [
            v.toLocaleString("en-US"),
            i ? (values[i - 1] - v).toLocaleString("en-US") : "—",
          ]),
        );
        assert.ok((await page.innerText("#flowCost")).includes("CNY " + cost + "."));
        assert.equal(await page.locator("#flowOpen").isEnabled(), counts.published > 0);
        if (counts.published) {
          await page.click("#flowOpen");
          assert.equal(await page.inputValue("#source"), "field-" + source);
          assert.equal(await page.inputValue("#group"), group === "all" ? "" : group);
          assert.equal(
            (await page.innerText("#dates")).split(" ")[0].replaceAll(",", ""),
            String(counts.published),
          );
          await go("methods");
        }
        screeningScopes++;
      }
    }
    await page.selectOption("#flowGroup", "all");
    await page.selectOption("#flowSource", "all");
  }
  const samplingGroups = await page.locator("#samples button").count();
  if (mode !== "preview" || samplingGroups) {
    assert.equal(samplingGroups, 5);
    await page.locator("#budget summary").click();
    await page.locator("#budget").scrollIntoViewIfNeeded();
    await screenshot("sampling");
    for (const sample of ["steam", "supplement", "depth", "light", "forum"]) {
      const key = "sample-" + sample;
      const row = page.locator(`#samples [data-source="${key}"]`);
      const games = await row.getAttribute("data-games");
      const notes = await row.getAttribute("data-notes");
      const name = await row
        .locator("span")
        .first()
        .evaluate((span) => span.firstChild.textContent);
      await row.click();
      assert.equal(await page.inputValue("#source"), key);
      assert.equal((await page.innerText("#found")).split(" ")[0].replaceAll(",", ""), games);
      assert.equal((await page.innerText("#dates")).split(" ")[0].replaceAll(",", ""), notes);
      assert.ok(await page.locator("#detail article.note").count());
      for (const details of await page.locator("#detail article.note details").allTextContents())
        assert.ok(details.includes(name));
      await go("methods");
    }
  }
  let allocationChecks = 0;
  if (mode !== "preview" || allocation) {
    assert.equal(await page.inputValue("#cap"), "10000");
    assert.equal(await page.inputValue("#gain"), "newly_qualified");
    await page.locator("#strategies").scrollIntoViewIfNeeded();
    await screenshot("expansion");
    for (const limit of ["1000", "5000", "10000", "25000"]) {
      await page.selectOption("#cap", limit);
      for (const gain of [
        "newly_qualified",
        "newly_qualified_clear",
        "first_review",
        "new_game_topics",
        "retained_review_notes",
      ]) {
        await page.selectOption("#gain", gain);
        const rows = await page
          .locator("#orders .sample-row")
          .evaluateAll((nodes) =>
            nodes.map((n) => [
              n.dataset.policy,
              Number(n.querySelector("b").textContent.replaceAll(",", "")),
              n.lastElementChild.textContent,
              n.querySelector("svg rect:last-child").getAttribute("width"),
            ]),
          );
        assert.equal(rows.length, 5);
        const largest = Math.max(1, ...rows.map((r) => r[1]));
        for (const [name, value, cost, width] of rows) {
          const sample = allocation[limit][name];
          assert.equal(value, sample[gain]);
          assert.equal(cost, sample.estimated_cny.toFixed(2));
          assert.ok(Math.abs(parseFloat(width) - (100 * value) / largest) < 0.001);
        }
        allocationChecks++;
      }
    }
  }
  const languageGroups = await page.locator("#languages button").count();
  assert.equal(languageGroups, 3);
  for (const kind of ["only-english", "both-languages", "only-schinese"]) {
    const b = page.locator(`#languages [data-depth="${kind}"]`);
    const n = await b.locator("b").innerText();
    await b.click();
    assert.equal(await page.inputValue("#depth"), kind);
    assert.equal(await page.inputValue("#source"), "review");
    assert.equal((await page.innerText("#found")).split(" ")[0], n);
    for (const [lang, label] of [
      ["english", "English"],
      ["schinese", "Simplified Chinese"],
    ]) {
      await page.selectOption("#source", "lang-" + lang);
      const note = page.locator("#detail article.note");
      if (kind === "both-languages" || kind === "only-" + lang) {
        assert.ok(await note.count());
        for (const title of await note.locator(".tags span:nth-child(3)").allTextContents())
          assert.equal(title, label);
      } else assert.equal(await note.count(), 0);
    }
    await go("methods");
  }
  const reactionCells = await page.locator("#voteMatrix button").count();
  assert.equal(reactionCells, 4);
  for (const vote of ["up", "down"]) {
    for (const stance of ["positive", "negative"]) {
      const filter = `vote-${vote}-${stance}`;
      await page.click(`button[data-filter="${filter}"]`);
      assert.equal(await page.inputValue("#source"), filter);
      const labels = await page.locator("#detail .note").first().locator(":scope > dl dd").allTextContents();
      assert.ok(labels.includes(stance));
      assert.ok(labels.includes(vote === "up" ? "Recommended" : "Not recommended"));
      await go("methods");
    }
  }
  await page.click("#timer");
  assert.equal(await page.locator("#detail h2").innerText(), "Catan Universe");
  assert.equal(await page.locator("#detail .note").count(), 1);
  assert.equal(await page.inputValue("#source"), "vote-up-negative");
  await screenshot("reaction");
  await go("methods");
  await page.click("#try");
  assert.equal(await page.inputValue("#source"), "players");
  assert.deepEqual(issues, []);
  await context.close();
  return {
    width,
    height,
    openMs: elapsed,
    sources,
    reactionCells,
    languageGroups,
    samplingGroups,
    screeningScopes,
    depthChecks,
    secondReadings,
    additions,
    updateRevisions: snapshot.additions ?
      [snapshot.additions.first.revision, snapshot.additions.second.revision] : [],
    allocationChecks,
    mechanicCells,
    sourceYear,
    externalRequests: 0,
    overflow: false,
    revision,
  };
}

(async () => {
  await fs.mkdir(out, { recursive: true });
  const browser = await { chromium, webkit }[engine].launch();
  try {
    const pages = [];
    const raw = (await fs.readFile(file, "utf8")).match(/id="payload">([a-zA-Z0-9+/=]+)<\/script>/)[1];
    const snapshot = JSON.parse(gunzipSync(Buffer.from(raw, "base64")).toString("utf8"));
    const depth = documentDepth(snapshot);
    for (const [w, h] of profiles) pages.push(await exercise(browser, w, h, snapshot, depth));
    const report = {
      engine,
      version: browser.version(),
      mode,
      sha256: createHash("sha256")
        .update(await fs.readFile(file))
        .digest("hex"),
      pages,
    };
    await fs.writeFile(path.join(out, `${engine}-explorer.json`), `${JSON.stringify(report, null, 2)}\n`);
    console.log(
      engine,
      report.pages.map((p) => p.openMs),
    );
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
