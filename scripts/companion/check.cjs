// This process runs in a network namespace with only the granted build and browser dependencies.
"use strict";
const { chromium } = require("playwright");
const { createHash } = require("node:crypto");
const { createInterface } = require("node:readline");

const send = (value) => process.stdout.write(JSON.stringify(value) + "\n");
const hash = (value) => createHash("sha256").update(value).digest("hex");

async function surface(page) {
	// The game owns all strings. Send short visible labels, never its code, paths or error text.
	const raw = await page.evaluate(() => {
		const state = window.gameQA?.state();
		const clip = (value, n = 160) =>
			String(value ?? "")
				.replace(/\s+/g, " ")
				.trim()
				.slice(0, n);
		const visible = (element) =>
			!element.closest("[inert]") &&
			element.checkVisibility({
				opacityProperty: true,
				visibilityProperty: true,
			}) &&
			element.getBoundingClientRect().width > 0 &&
			element.getBoundingClientRect().height > 0;
		if (
			!state ||
			!["play", "reward", "won", "lost"].includes(state.phase) ||
			![state.stage, state.turn].every(
				(n) => Number.isSafeInteger(n) && n >= 0,
			) ||
			!Array.isArray(state.actions) ||
			state.actions.length > 35 ||
			state.actions.some(
				(t) => typeof t !== "string" || !t.trim() || t.length > 120,
			) ||
			state.actions.length !== new Set(state.actions).size
		)
			return { fault: "invalid_state" };
		const closed = state.phase === "won" || state.phase === "lost";
		if (closed && state.actions.length) return { fault: "terminal_actions" };
		const root = document.querySelector("dialog:modal") || document.body;
		const buttons = [
			...root.querySelectorAll("button[data-action]:enabled"),
		].filter(visible);
		const issues = [];
		const report = (kind, item = "", expected = "", observed = "") => {
			if (issues.length < 12)
				issues.push({
					kind,
					item: clip(item),
					expected: clip(expected),
					observed: clip(observed),
				});
		};
		const moves = [];
		for (const id of state.actions) {
			const candidates = buttons.filter((el) => el.dataset.action === id);
			if (candidates.length !== 1) {
				report("missing_or_duplicate_button", id, 1, candidates.length);
				continue;
			}
			const el = candidates[0];
			const label = clip(
				el.getAttribute("aria-label") || el.innerText || el.title,
			);
			if (!label) report("unnamed_button", id);
			const r = el.getBoundingClientRect();
			const center = document.elementFromPoint(
				r.x + r.width / 2,
				r.y + r.height / 2,
			);
			if (!center || !el.contains(center)) {
				report("covered_button", id);
				continue;
			}
			if (label && moves.some((m) => m.label === label))
				report("same_label", id, "distinct labels", label);
			moves.push({
				id,
				label,
				predict: clip(el.getAttribute("data-next-phase"), 16),
			});
		}
		for (const el of buttons) {
			if (!state.actions.includes(el.dataset.action))
				report("unexpected_button", el.dataset.action);
		}
		if (!closed && !state.actions.length) report("no_legal_action");
		const meters = [];
		for (const el of [...root.querySelectorAll("[data-meter]")]
			.filter(visible)
			.slice(0, 24)) {
			const id = clip(el.dataset.meter, 60);
			const expected = Object.hasOwn(state.meters || {}, id)
				? clip(state.meters[id])
				: null;
			const observed = clip(el.innerText);
			if (expected === null || observed !== expected)
				report("meter_mismatch", id, expected ?? "missing", observed);
			meters.push({ id, expected, observed });
		}
		const snapshot = JSON.stringify(state);
		if (snapshot.length > 64000) return { fault: "state_too_large" };
		return {
			snapshot,
			phase: state.phase,
			stage: state.stage,
			turn: state.turn,
			moves,
			meters,
			issues,
			summary: clip(state.summary, 260),
			surface: clip(root.innerText, 4000),
		};
	});
	if (raw.fault) return raw;
	const { snapshot, surface: screen, ...visible } = raw;
	return { ...visible, state: hash(snapshot), view: hash(screen) };
}

async function main() {
	const cfg = JSON.parse(process.argv[2]);
	const browser = await chromium.launch({
		args: ["--disable-gpu", "--disable-webgl"],
	});
	let context, page, board;
	try {
		send({ engine: browser.version() });
		for await (const line of createInterface({
			input: process.stdin,
			crlfDelay: Infinity,
		})) {
			const { action } = JSON.parse(line);
			if (action === null) {
				await context?.close();
				context = await browser.newContext({
					viewport: { width: cfg.width, height: cfg.height },
					acceptDownloads: false,
					offline: true,
					serviceWorkers: "block",
					reducedMotion: "reduce",
					deviceScaleFactor: 1,
				});
				context.setDefaultTimeout(3000);
				let problem = "";
				page = await context.newPage();
				page.on("pageerror", () => {
					problem = "script_error";
				});
				page.on("requestfailed", () => {
					if (!problem) problem = "missing_asset";
				});
				context.on("page", (p) => {
					problem = "unexpected_window";
					void p.close();
				});
				await context.route("**/*", (r) => {
					const url = r.request().url();
					if (url.startsWith("file:///game/") || url.startsWith("data:"))
						return r.continue();
					problem = "external_request";
					return r.abort();
				});
				page.fault = () => problem;
				await page.goto("file:///game/index.html?seed=" + cfg.seed, {
					timeout: 8000,
				});
				if (!problem) {
					try {
						await page.waitForFunction(() => window.gameQA?.state?.()?.phase);
					} catch {
						send({ fault: problem || "missing_adapter" });
						break;
					}
				}
			} else {
				if (!board?.moves.some((m) => m.id === action)) {
					send({ fault: "unknown_action" });
					break;
				}
				const before = await page.evaluate(() =>
					JSON.stringify(window.gameQA.state()),
				);
				if (hash(before) !== board.state) {
					send({ fault: "unstable_state" });
					break;
				}
				const root = (await page.locator("dialog:modal").count())
					? "dialog:modal"
					: "body";
				const controls = page.locator(
					root + " button[data-action]:enabled:visible",
				);
				const index = await controls.evaluateAll(
					(els, id) => els.findIndex((el) => el.dataset.action === id),
					action,
				);
				if (index < 0) {
					send({ fault: "missing_control" });
					break;
				}
				try {
					await controls.nth(index).click();
				} catch {
					send({ fault: "blocked_click" });
					break;
				}
				if (!page.fault()) {
					try {
						await page.waitForFunction(
							(old) => JSON.stringify(window.gameQA.state()) !== old,
							before,
						);
					} catch {
						send({ fault: page.fault() || "no_progress" });
						break;
					}
				}
			}
			if (page.fault()) {
				send({ fault: page.fault() });
				break;
			}
			await page.evaluate(
				() =>
					new Promise((resolve) =>
						requestAnimationFrame(() => requestAnimationFrame(resolve)),
					),
			);
			board = await surface(page);
			if (page.fault()) {
				send({ fault: page.fault() });
				break;
			}
			send(board);
			if (board.fault) break;
		}
	} finally {
		await browser.close();
	}
}
main().catch(() => {
	send({ fault: "browser_failed" });
	process.exitCode = 1;
});
