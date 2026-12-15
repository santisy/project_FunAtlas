/* Offline input driver. The policy receives only UI text, legal controls and public counters. */
"use strict";
const { chromium } = require("playwright");
const { createHash } = require("node:crypto");
const { createInterface } = require("node:readline");

const send = data => process.stdout.write(JSON.stringify(data) + "\n");
const hash = data => createHash("sha256").update(JSON.stringify(data)).digest("hex");

async function readBoard(page) {
  const view = await page.evaluate(() => {
    const visible = el => !el.closest("[inert]") &&
      el.checkVisibility({ opacityProperty: true, visibilityProperty: true }) &&
      el.getBoundingClientRect().width > 0 && el.getBoundingClientRect().height > 0;
    const state = window.gameQA.state();
    const surface = document.querySelector("dialog:modal") || document.body;
    const buttons = [...surface.querySelectorAll("button[data-action]:enabled")].filter(visible);
    const clean = value => String(value || "").replace(/\s+/g, " ").trim();
    const controls = state.actions.map(id => {
      const el = buttons.find(b => b.dataset.action === id);
      if (!el) throw Error("A legal action has no visible control");
      const name = clean(el.getAttribute("aria-label") || el.innerText || el.title || id);
      return { id, name: name.slice(0, 180) };
    });
    const summary = typeof state.summary === "string" ? clean(state.summary).slice(0, 500) : "";
    const screen = clean(surface.innerText);
    return {
      state,
      text: (summary && !screen.startsWith(summary) ? summary + " | " + screen : screen).slice(0, 2200),
      controls
    };
  });
  const { phase, turn, stage } = view.state;
  return { phase, turn, stage, text: view.text, controls: view.controls, digest: hash(view.state) };
}

async function main() {
  const seed = Number(process.argv[2]);
  const browser = await chromium.launch({ args: ["--disable-gpu", "--disable-webgl"] });
  try {
    const page = await browser.newPage({
      viewport: { width: 1366, height: 768 }, serviceWorkers: "block", acceptDownloads: false,
      offline: true, reducedMotion: "reduce", deviceScaleFactor: 1
    });
    page.setDefaultTimeout(4500);
    let fault = "";
    page.on("pageerror", () => { fault = "uncaught game exception"; });
    page.on("requestfailed", () => { fault = "failed asset request"; });
    page.on("popup", p => { fault = "unexpected popup"; void p.close(); });
    await page.route("**/*", r => {
      const uri = r.request().url();
      if (uri.startsWith("file:///game/") || uri.startsWith("data:")) return r.continue();
      fault = "external request blocked";
      return r.abort();
    });
    await page.goto("file:///game/index.html?seed=" + seed, {timeout: 10000});
    await page.waitForFunction(() => window.gameQA?.state()?.phase === "play");
    const input = createInterface({input: process.stdin, crlfDelay: Infinity});
    let view;
    const inspect = async () => {
      await page.waitForFunction(() => {
        const buttons = [...document.querySelectorAll("button[data-action]:enabled")];
        return window.gameQA.state().actions.every(id => buttons.some(b =>
          b.dataset.action === id && b.checkVisibility({ opacityProperty: true, visibilityProperty: true })));
      });
      view = await readBoard(page);
      if (fault) throw Error(fault);
      send(view);
    };
    await inspect();
    for await (const line of input) {
      const { action } = JSON.parse(line);
      if (!view.controls.some(btn => btn.id === action)) throw Error("Stale control");
      const surface = await page.locator("dialog:modal").count() ? "dialog:modal" : "body";
      const buttons = page.locator(surface + " button[data-action]:enabled:visible").filter({
        visible: true
      });
      const index = await buttons.evaluateAll((els, id) => els.findIndex(b => b.dataset.action === id), action);
      if (index < 0) throw Error("Missing control");
      const previous = await page.evaluate(() => JSON.stringify(window.gameQA.state()));
      if (hash(JSON.parse(previous)) !== view.digest) throw Error("Board changed before click");
      await buttons.nth(index).click();
      await page.waitForFunction(old => JSON.stringify(window.gameQA.state()) !== old, previous);
      await inspect();
    }
  } finally {
    await browser.close();
  }
}

main().catch(err => {
  send({error: String(err.message).split("\n")[0].slice(0, 180)});
  process.exitCode = 1;
});
