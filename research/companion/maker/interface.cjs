// Independent oracle written only after the two original games were sealed.
"use strict";
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const ids = ["poppy", "daisy", "bell"];
const names = ["Poppy", "Daisy", "Bluebell"];
const swap = process.argv[2] === "slot-2";
const target = swap ? 6 : 9;
const paths = Array.from({ length: 27 }, (_, i) => [
	Math.floor(i / 9),
	Math.floor(i / 3) % 3,
	i % 3,
]);
const sizes = [
	[320, 568],
	[375, 667],
	[390, 844],
	[768, 1024],
	[1024, 619],
	[1366, 768],
];
// In slot 1 each earlier pick adds one to the next offer, less two per repeat.
// In slot 2 the chosen value moves clockwise after scoring.
function offers(history) {
	if (!swap)
		return ids.map(
			(_, i) =>
				2 + i + history.length - 2 * history.filter((x) => x === i).length,
		);
	return ids.map((_, i) => {
		let pos = i;
		for (const x of history.slice().reverse()) {
			if (pos === x) pos = (x + 1) % 3;
			else if (pos === (x + 1) % 3) pos = x;
		}
		return pos + 1;
	});
}
function check(history, view) {
	const gains = history.map((x, i) => offers(history.slice(0, i))[x]);
	const honey = gains.reduce((sum, n) => sum + n, 0);
	assert.equal(view.honey, honey);
	assert.deepEqual(
		view.history,
		history.map((x) => ids[x]),
	);
	assert.equal(
		view.phase,
		history.length < 3 ? "play" : honey === target ? "won" : "lost",
	);
	assert.equal(view.clipped.length, 0, JSON.stringify([history, view.clipped]));
	assert.equal(view.horizontalOverflow, 0);
	assert.equal(view.meter, honey);
	assert.ok(view.goal.includes(String(target)));
	if (history.length === 3) {
		assert.deepEqual(view.options, []);
		assert.equal(
			view.verdict,
			honey === target ? "Sweet success!" : "So close!",
		);
		assert.ok(view.detail.includes(gains.join(" + ") + " = " + honey));
		return;
	}
	assert.equal(view.options.length, 3);
	view.options.forEach((caption, i) => {
		const values = caption.match(/\d+/g).map(Number);
		assert.equal(values[0], offers(history)[i]);
		if (swap && history.length < 2)
			assert.ok(caption.includes(names[(i + 1) % 3]));
		if (!swap && history.length === 1)
			assert.deepEqual(
				values.slice(1),
				[...new Set(offers([...history, i]))].sort((a, b) => a - b),
			);
	});
}
async function read(p) {
	return p.evaluate(() => {
		const state = window.gameQA.state();
		const text = (s) => document.querySelector(s).textContent;
		const list = (s) =>
			[...document.querySelectorAll(s)].filter(
				(e) => e.getClientRects().length,
			);
		// The decorative flower background deliberately extends past its clip.
		// Measure the rendered text itself against the button or the visible content box.
		const clipped = [];
		for (const e of list(
			".flower strong,.effect,#goal,#detail,#rule,#message,#again,[data-meter],#tips li",
		)) {
			const box = (e.closest(".flower") || e).getBoundingClientRect();
			const range = document.createRange();
			range.selectNodeContents(e);
			for (const line of range.getClientRects()) {
				if (
					line.left < Math.max(0, box.left) - 2 ||
					line.right > Math.min(innerWidth, box.right) + 2 ||
					(e.closest(".flower") &&
						(line.top < box.top || line.bottom > box.bottom))
				) {
					clipped.push([
						e.id || e.className,
						line.left,
						line.right,
						box.left,
						box.right,
						e.textContent,
					]);
				}
			}
		}
		return {
			clipped,
			horizontalOverflow: document.documentElement.scrollWidth - innerWidth,
			history: state.history,
			phase: state.phase,
			honey: state.meters.Honey,
			meter: Number(text("[data-meter]")),
			goal: text("#goal"),
			detail: text("#detail"),
			verdict: text("#verdict"),
			options: list(".effect").map((e) => e.textContent),
			scrollHeight: document.documentElement.scrollHeight,
			focus: document.activeElement.id,
			dialog: document.querySelector("#how").open,
		};
	});
}
async function audit(browser, width, height) {
	const context = await browser.newContext({
		viewport: { width, height },
		offline: true,
		reducedMotion: "reduce",
		hasTouch: width <= 390,
	});
	const p = await context.newPage();
	p.setDefaultTimeout(6500);
	const errors = [];
	p.on("pageerror", (e) => errors.push(e.message));
	p.on("console", (m) => {
		if (m.type() === "error") errors.push(m.text());
	});
	await p.goto("file:///game/index.html?seed=733");
	await p.evaluate(() => document.fonts.ready);
	await p.locator("#help").click();
	assert.ok((await read(p)).dialog);
	check([], await read(p));
	assert.equal(await p.locator("#tips li").count(), 3);
	await p.keyboard.press("1");
	await p.locator("#close").click();
	assert.equal((await read(p)).dialog, false);
	check([], await read(p));
	await p.locator(".flower").first().focus();
	await p.keyboard.press("Enter");
	check([0], await read(p));
	await p.keyboard.press("?");
	assert.equal((await read(p)).dialog, true);
	await p.keyboard.press("Escape");
	await p.locator("#restart").click();
	check([], await read(p));
	if (width <= 390) {
		await p.locator(".flower").last().tap();
		check([2], await read(p));
		await p.locator("#restart").tap();
	}
	const unique = new Set([""]);
	let scroll = 0,
		won = 0;
	for (const path of paths) {
		const history = [];
		for (const i of path) {
			await p.keyboard.press(String(i + 1));
			history.push(i);
			unique.add(history.join(""));
			const v = await read(p);
			check(history, v);
			scroll = Math.max(scroll, v.scrollHeight - height);
			if (v.phase === "won") won++;
		}
		await p.keyboard.press("3");
		const final = await read(p);
		check(path, final);
		assert.equal(final.focus, "again");
		await p.keyboard.press("Enter");
		check([], await read(p));
	}
	assert.deepEqual(errors, []);
	await context.close();
	return {
		width,
		height,
		won,
		lost: paths.length - won,
		positions: unique.size,
		vertical_scroll_px: scroll,
		tap: width <= 390,
	};
}
(async () => {
	const browser = await chromium.launch({
		args: ["--disable-gpu", "--disable-webgl"],
	});
	try {
		const rows = [];
		for (const [w, h] of sizes) rows.push(await audit(browser, w, h));
		console.log(JSON.stringify({ chromium: browser.version(), rows }));
	} finally {
		await browser.close();
	}
})().catch((e) => {
	console.error(e);
	process.exitCode = 1;
});
