// The distribution page adds a practice visit, tabs and a ballot. Exercise the
// visible controls instead of calling the game or the study's internal functions.
"use strict";
const { chromium } = require("../../eval/v02/node_modules/playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const { createHash } = require("node:crypto");
const browserErrors = [];
const ids = ["poppy", "daisy", "bell"];
const totals = { games: 0, routes: 0, columns: 0 };
async function round(page, swap) {
	const text = (s) => page.locator(s).textContent();
	const press = (k) => page.keyboard.press(k);
	assert.match(await text("#goal"), new RegExp(String(swap ? 6 : 9)));
	assert.equal(await text("[data-meter=Honey]"), "0");
	await press("2");
	assert.equal(await text("[data-meter=Honey]"), "0");
	await page.click("#help");
	await press("1");
	assert.equal(await text("[data-meter=Honey]"), "0");
	await page.click("#close");
	await page.click('[data-action="poppy"]');
	assert.equal(await text("[data-meter=Honey]"), swap ? "1" : "2");
	assert.equal(await text("#poppy-effect"), swap ? "1 → 2" : "2 → 1");
	assert.equal(await text("#daisy-effect"), swap ? "2 → 1" : "3 → 4");
	assert.equal(await text("#bell-effect"), swap ? "3 → 3" : "4 → 5");
	assert.equal(await page.locator(".flower:disabled").count(), 3);
	await page.click("#continue");
	assert.equal(await text("[data-meter=Honey]"), "0");
	await press("3");
	await page.click("#restart");
	assert.equal(await text("[data-meter=Honey]"), "0");
	totals.games++;
}
async function allRoutes(page, swap) {
	let wins = 0;
	for (let j = 0; j < 27; j++) {
		await page.click("#restart");
		const nums = swap ? [1, 2, 3] : [2, 3, 4];
		let honey = 0;
		for (const i of [Math.floor(j / 9), Math.floor(j / 3) % 3, j % 3]) {
			const effect = await page.locator("#" + ids[i] + "-effect").textContent();
			assert.equal(Number(effect.match(/[0-9]+/)[0]), nums[i]);
			await page.keyboard.press(String(i + 1));
			honey += nums[i];
			assert.equal(
				Number(await page.locator("[data-meter=Honey]").textContent()),
				honey,
			);
			if (swap) {
				const next = (i + 1) % 3;
				[nums[i], nums[next]] = [nums[next], nums[i]];
			} else for (let k = 0; k < 3; k++) nums[k] += k === i ? -1 : 1;
		}
		const won = honey === (swap ? 6 : 9);
		assert.equal(
			await page.locator("#verdict").textContent(),
			won ? "Sweet success!" : "So close!",
		);
		if (won) wins++;
		totals.routes++;
	}
	assert.equal(wins, 7);
}
async function compare(browser, url, online) {
	const page = await browser.newPage({
		viewport: online
			? { width: 1280, height: 780 }
			: { width: 320, height: 568 },
		hasTouch: !online,
	});
	const swapFirst = online;
	page.on("console", (m) => {
		if (m.type() === "error" && !m.text().includes("net::ERR_FAILED"))
			browserErrors.push(m.text());
	});
	page.on("pageerror", (m) => browserErrors.push(m.message));
	page.setDefaultTimeout(4500);
	await page.addInitScript((swap) => {
		// Select both sides of the random assignment in independent test contexts.
		const native = crypto.getRandomValues.bind(crypto);
		crypto.getRandomValues = (a) => {
			native(a);
			if (a.length === 17) a[0] = Number(swap);
			return a;
		};
	}, swapFirst);
	const attempts = [];
	await page.route("**/ballots", async (route) => {
		assert.ok(online);
		attempts.push(route.request().postData());
		if (attempts.length === 1) {
			const res = await route.fetch();
			assert.equal(res.status(), 200);
			await route.abort();
		} else await route.continue();
	});
	await page.goto(url);
	assert.ok(await page.locator("#vote").isDisabled());
	assert.equal(await page.locator("#evidence").innerText(), "");
	await round(page, swapFirst);
	if (online) await page.click("[data-action=poppy]");
	else await page.tap("[data-action=poppy]");
	await page.click("#tabB");
	await round(page, !swapFirst);
	await page.click("#tabA");
	await page.reload();
	assert.equal(
		await page.locator("#tabA").getAttribute("aria-pressed"),
		"true",
	);
	assert.equal(
		await page.locator("[data-meter=Honey]").textContent(),
		swapFirst ? "1" : "2",
	);
	await page.keyboard.type("23");
	assert.ok(await page.locator("#vote").isDisabled());
	await page.click("#continue");
	await page.keyboard.type("333");
	assert.ok(await page.locator("#vote").isEnabled());
	assert.equal(attempts.length, 0);
	for (const label of ["A", "B"]) {
		await page.click("#tab" + label);
		await allRoutes(page, label === "A" ? swapFirst : !swapFirst);
	}
	await page.click("#continue");
	await page.check("input[value=A]");
	await page.focus("#notes");
	await page.keyboard.type("123? <b>text</b>");
	assert.ok(!(await page.locator("#how").isVisible()));
	await page.click("#submit");
	await page.waitForSelector("#results[open] .maker");
	if (online) {
		await page.waitForFunction(() =>
			document
				.querySelector("#receipt")
				.textContent.includes("Retrying automatically"),
		);
		await page.reload();
		await page.click("#vote");
		await page.waitForFunction(() =>
			document
				.querySelector("#receipt")
				.textContent.includes("Saved on this server"),
		);
		assert.equal(attempts.length, 2);
		assert.equal(attempts[0], attempts[1]);
	} else {
		assert.equal(attempts.length, 0);
		assert.match(
			await page.locator("#receipt").innerText(),
			/only on this device/,
		);
		assert.equal(
			(
				await page.evaluate(() =>
					performance
						.getEntriesByType("resource")
						.filter((e) => /^https?:/.test(e.name)),
				)
			).length,
			0,
		);
	}
	assert.equal(await page.locator(".voter-note b").count(), 0);
	const cols = page.locator(".maker");
	assert.equal(await cols.count(), 2);
	assert.equal(await page.locator(".exchange").count(), 15);
	assert.equal(await page.locator(".exchange > .raw").count(), 30);
	const original = [];
	for (let i = 0; i < 2; i++) {
		const col = cols.nth(i);
		const enabled = i === 0 ? swapFirst : !swapFirst;
		assert.equal(
			await col.locator("h3 strong").innerText(),
			enabled ? "With FunAtlas" : "Without FunAtlas",
		);
		const prompts = await col
			.locator(".phase > details:first-of-type pre")
			.allTextContents();
		assert.equal(prompts.length, 2);
		original.push(prompts);
		if (enabled) {
			await col.getByRole("button", { name: "Questions" }).click();
			assert.equal(await col.locator(".exchange[open]").count(), 4);
			assert.match(await col.innerText(), /deterministic three-pick/);
		}
		const raw = await col
			.locator(":scope > details:last-child pre")
			.textContent();
		const [checksum, ...source] = raw.split("\n\n");
		assert.equal(
			createHash("sha256").update(source.join("\n\n")).digest("hex"),
			checksum,
		);
		const download = page.waitForEvent("download");
		await col.locator(".download").click();
		const file = await download;
		assert.equal(await file.failure(), null);
		const report = await fs.readFile(await file.path(), "utf8");
		assert.match(report, /<!doctype html>/i);
		assert.match(report, /27/);
		totals.columns++;
	}
	assert.deepEqual(original[0], original[1]);
	const overflow = await page.evaluate(() =>
		[document.body, ...document.querySelectorAll("#results,.maker")].some(
			(x) => x.scrollWidth > x.clientWidth + 1,
		),
	);
	assert.equal(overflow, false);
	await page.click("#fresh");
	assert.ok(await page.locator("#vote").isDisabled());
	assert.equal(await page.locator(".maker").count(), 0);
	await page.close();
}
(async () => {
	const browser = await chromium.launch();
	try {
		for (const [i, url] of process.argv.slice(2).entries())
			await compare(browser, url, i === 0);
		assert.deepEqual(browserErrors, []);
		console.log(JSON.stringify(totals));
	} finally {
		await browser.close();
	}
})().catch((e) => {
	console.error(e);
	process.exitCode = 1;
});
