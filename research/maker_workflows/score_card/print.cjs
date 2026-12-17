const { chromium } = require("playwright");
const path = require("node:path");
const { pathToFileURL } = require("node:url");

async function render() {
	const prefix = path.resolve(process.argv[2]);
	const browser = await chromium.launch({
		args: ["--disable-webgl", "--disable-gpu"],
	});
	const problems = [];
	try {
		const ctx = await browser.newContext({
			offline: true,
			javaScriptEnabled: false,
		});
		const page = await ctx.newPage();
		page.on("request", (req) => {
			if (!/^(data|file):/.test(req.url())) problems.push("remote asset");
		});
		await page.goto(pathToFileURL(prefix + ".html").href);
		for (const w of [320, 360, 650, 701, 745, 810, 1100]) {
			await page.setViewportSize({ width: w, height: 1100 });
			if (
				await page.evaluate(
					() => document.documentElement.scrollWidth > innerWidth,
				)
			)
				problems.push({ width: w });
		}
		await page.emulateMedia({ media: "print" });
		await page.setViewportSize({ width: 794, height: 1123 });
		const heights = await page
			.locator("main")
			.evaluateAll((pages) => pages.map((x) => x.offsetHeight));
		await page.screenshot({ path: prefix + ".png", fullPage: true });
		const file = await page.pdf({
			path: prefix + ".pdf",
			preferCSSPageSize: true,
			printBackground: true,
			tagged: true,
		});
		const pages = file.toString("latin1").match(/\/Type\s*\/Page\b/g).length;
		console.log({ problems, pages, heights });
		if (problems.length || pages !== 2 || heights.some((n) => n > 1122))
			throw Error("Page geometry");
	} finally {
		await browser.close();
	}
}
render();
