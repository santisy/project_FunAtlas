const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const { pathToFileURL } = require("node:url");
const path = require("node:path");
const file = path.resolve(
	process.argv[2] || ".cache/work/knowledge/FunAtlas-Design-Knowledge.html",
);
const out = path.dirname(file);
async function run() {
	const browser = await chromium.launch({
		args: ["--disable-gpu", "--disable-webgl"],
	});
	const errors = [];
	try {
		const page = await browser.newPage({ offline: true });
		page.on("pageerror", (e) => errors.push(e.message));
		page.on("request", (req) => {
			if (!/^(file|data):/.test(req.url())) errors.push("Unexpected request");
		});
		await page.goto(pathToFileURL(file).href);
		const click = (selector) => page.locator(selector).click({ timeout: 3500 });
		const screen = async (width) => {
			await page.setViewportSize({ width, height: 920 });
			const overflow = await page.evaluate(
				() => document.documentElement.scrollWidth > innerWidth,
			);
			assert(!overflow, "Page too wide at " + width);
		};
		assert.match(await page.locator("#panel h2").innerText(), /Wyldernook/);
		for (const width of [320, 375, 768, 1080]) await screen(width);
		await page.screenshot({
			path: path.join(out, "first.png"),
			fullPage: true,
		});
		for (let i = 0; i < 14; i++) {
			await page.locator("select").selectOption(String(i));
			assert.match(await page.locator(".callout").innerText(), /./);
			await screen(350);
			await screen(960);
		}
		await click('[data-tab="examples"]');
		let n = 0;
		for (let i = 0; i < 6; i++) {
			await click('[data-case="' + i + '"]');
			const before = await page.locator("#proposal").innerText();
			await screen(320);
			await screen(1060);
			const num = await page.locator("[data-source]").count();
			for (let j = 0; j < num; j++) {
				const selector = '[data-source="' + j + '"]';
				await click(selector);
				assert.match(
					await page.locator("#proposal").innerText(),
					/hypothesis withheld/i,
				);
				await click('[data-case="' + ((i + 1) % 6) + '"]');
				assert.doesNotMatch(
					await page.locator("#proposal").innerText(),
					/hypothesis withheld/i,
				);
				await click('[data-case="' + i + '"]');
				await click(selector);
				assert.equal(await page.locator("#proposal").innerText(), before);
				n++;
			}
		}
		await click('[data-tab="audit"]');
		for (const [type, size] of [
			["changes", 60],
			["statements", 240],
		]) {
			await click('[data-reading="' + type + '"]');
			assert.equal(await page.locator("option").count(), size);
			await page.locator("select").selectOption(String(size - 1));
			await click("#records summary");
			await screen(320);
			await screen(1040);
		}
		assert.equal(n, 25);
		assert.deepEqual(errors, []);
		console.log(
			"Verified 14 contexts, 25 withdrawals and restorations, 6 examples, both audits and offline layout.",
		);
	} finally {
		await browser.close();
	}
}
run().catch((e) => {
	console.error(e);
	process.exitCode = 1;
});
