// Read every study slot from the public HTML, including grades and missing replies.
"use strict";
const { chromium } = require("../../eval/v02/node_modules/playwright");
const assert = require("node:assert/strict");
const { pathToFileURL } = require("node:url");
(async () => {
	const browser = await chromium.launch();
	const errors = [],
		network = [];
	try {
		const p = await browser.newPage({ viewport: { width: 1320, height: 920 } });
		p.on("pageerror", (e) => errors.push(e.message));
		p.on("console", (e) => {
			if (e.type() === "error") errors.push(e.text());
		});
		p.on("request", (r) => {
			if (/^https?:/.test(r.url())) network.push(r.url());
		});
		p.setDefaultTimeout(5000);
		await p.goto(pathToFileURL(process.argv[2]).href + "#player/puzzle-13");
		assert.equal(await p.locator("#case h2").innerText(), "Colorful Recolor");
		const reactions = await p.locator(".arm .response").allTextContents();
		assert.equal(reactions.length, 4);
		assert.match(reactions[0], /used the undo/);
		assert.match(reactions[1], /lack of undo/);
		assert.equal(reactions[0], reactions[3]);
		assert.equal(reactions[1], reactions[2]);
		const counts = {
			fact: [24, 120, 120, 26],
			player: [16, 120, 120, 8],
			design: [37, 21, 62],
			comparison: [61, 52, 7],
		};
		for (const [kind, expected] of Object.entries(counts)) {
			await p.click("#" + kind);
			const measured = await p.locator(".measure b").allTextContents();
			assert.deepEqual(measured.map(Number), expected);
			for (const width of [1280, 320]) {
				await p.setViewportSize({ width, height: 840 });
				const rows = await p.evaluate(() => {
					const list = document.querySelector("#list");
					let valid = 0,
						missing = 0,
						overflow = 0,
						ungraded = 0;
					const seen = new Set();
					for (const o of list.options) {
						list.value = o.value;
						list.dispatchEvent(new Event("change"));
						const item = document.querySelector("#case");
						if (!item.querySelector(".id")?.innerText.includes(o.value))
							continue;
						seen.add(o.value);
						for (const d of item.querySelectorAll("details")) d.open = true;
						if (document.body.scrollWidth > window.innerWidth + 1) overflow++;
						if (!item.querySelector(".arm")) missing++;
						if (item.querySelector(".warning")) ungraded++;
						valid++;
					}
					return [seen.size, valid, missing, overflow, ungraded];
				});
				assert.deepEqual(
					rows,
					[
						120,
						120,
						kind === "design" ? 5 : 0,
						0,
						kind === "comparison" ? 59 : 0,
					],
					JSON.stringify({ kind, width, rows }),
				);
			}
			await p.selectOption("#group", "puzzle");
			assert.equal(await p.locator("#list option").count(), 20);
			await p.fill("#find", "zz-no-matches");
			assert.ok(await p.locator("#next").isDisabled());
			await p.fill("#find", "");
			assert.ok(await p.locator("#next").isEnabled());
		}
		assert.deepEqual(errors, []);
		assert.deepEqual(network, []);
		console.log("480 assignments at both widths verified.");
	} finally {
		await browser.close();
	}
})().catch((err) => {
	console.error(err);
	process.exitCode = 1;
});
