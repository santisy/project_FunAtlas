// Usage: node check_reader.cjs report.html [output.pdf]. Requires Playwright.
const { strict: assert } = require("node:assert");
const { resolve } = require("node:path");
const { pathToFileURL } = require("node:url");
const { chromium } = require("playwright");

function inspect() {
	const by = (id) => document.getElementById(id);
	const { data: d } = JSON.parse(by("data").textContent);
	const report = { grids: 0, cases: 0, pairs: 0, checks: 0 };
	function check(b, why) {
		if (!b) throw new Error(why);
		report.checks++;
	}
	function select(id, value) {
		const input = by(id);
		input.value = value;
		check(input.value === value, id + " value");
		input.dispatchEvent(new Event("change", { bubbles: true }));
	}
	function click(key) {
		document.querySelector(key).click();
	}
	function question(t) {
		const node = by("caseBody");
		check(node.querySelector("h2")?.textContent === t.question, "Question");
		check(
			node.querySelector(".question details").textContent.includes(t.criterion),
			"Criterion",
		);
		check(!node.innerText.includes("undefined"), "Unbound value");
		report.cases++;
		return node;
	}
	function switchTo(tab) {
		click('#nav [data-tab="' + tab + '"]');
	}
	function row(card, keys, notes) {
		for (const k of keys) {
			check(card.textContent.includes(notes[k].statement), "Statement " + k);
			check(card.textContent.includes(notes[k].document), "Digest " + k);
		}
	}
	for (const n of [8, 3, 1]) {
		click('[data-cut="' + n + '"]');
		const x = by("rankPanel").querySelectorAll("button");
		check(x.length === 96, "All control squares");
		for (const square of x) {
			const k = square.dataset.case.split("/")[1];
			const rec = d.ranking.control[k];
			const a = rec.A.slice(0, n).includes(rec.target),
				b = rec.K.slice(0, n).includes(rec.target);
			check(
				square.className === (a ? (b ? "kept" : "lost") : b ? "won" : "miss"),
				"Square " + n + " " + k,
			);
			report.grids++;
		}
	}
	click('#rankPanel [data-case="search/s12"]');
	check(by("case").value === "s12", "Deep link");
	for (const [q, t] of Object.entries(d.tasks.control)) {
		select("case", q);
		const node = question(t),
			r = d.ranking.control[q];
		row(
			node,
			[r.target, ...r.A, ...r.K, ...d.target_writer.L[q].keys],
			d.notes,
		);
		check(node.querySelectorAll(".quads .tile").length === 4, "Missing rank");
	}
	select("slice", "lost");
	check(by("case").length === 2, "Loss filter");
	by("next").click();
	by("prev").click();
	switchTo("open");
	for (const phase of ["core", "wide", "matched"]) {
		if (phase !== "core" && !d.wide_keys) continue;
		click('[data-panel="' + phase + '"]');
		const tasks = phase === "matched" ? d.tasks.makers : d.tasks.open;
		check(
			by("case").length === (phase === "matched" ? 36 : 72),
			"Request count",
		);
		for (const opt of Array.from(by("case").options)) {
			const q = opt.value;
			select("case", q);
			const cards = question(tasks[q]).querySelectorAll(".column");
			const keys =
				phase === "matched"
					? [d.matched_keys.P[q], d.matched_keys.Q[q]]
					: phase === "wide"
						? [d.public_maker.E[q].keys, d.wide_keys[q]]
						: [d.public_maker.A[q].keys, d.public_maker.E[q].keys];
			keys.forEach((list, i) => row(cards[i], list, d.notes));
		}
	}
	switchTo("design");
	for (const initial of d.reviews ? [true, false] : [true]) {
		if (!initial) click('[data-round="review"]');
		for (const q of Object.keys(d.designs)) {
			select("case", q);
			const node = question(d.tasks.makers[q]);
			const visible = () => Array.from(node.querySelectorAll(".column"));
			check(
				visible().length === 2 && !node.querySelector(".paper"),
				"Masked comparison",
			);
			const before = visible().map((n) => n.querySelector("p").textContent);
			by("reveal").click();
			const answer = (k) =>
				initial ? d.designs[q][k] : d.reviews.changes[k][q];
			const pair = () => [by("left").value, by("right").value];
			check(
				pair().every((k, i) => answer(k).proposal === before[i]),
				"Order changed",
			);
			const inspectPair = () => {
				check(new Set(pair()).size === 2, "Duplicate arm");
				pair().forEach((a, i) => {
					const card = visible()[i],
						entry = answer(a);
					check(
						card.textContent.includes(entry.proposal) &&
							card.textContent.includes(entry.test),
						"Proposal drift",
					);
					row(card, entry.keys, d.notes);
				});
				report.pairs++;
			};
			inspectPair();
			const rest = Object.keys(
				initial ? d.designs[q] : d.reviews.changes,
			).filter((k) => !pair().includes(k));
			select("left", rest[0]);
			select("right", rest[1]);
			inspectPair();
			by("reveal").click();
			check(!node.querySelector(".paper"), "Unmasked reset");
		}
	}
	switchTo("method");
	check(by("protocol").querySelectorAll("table").length >= 7, "Methods tables");
	switchTo("home");
	return report;
}

async function run() {
	const errors = [];
	const browser = await chromium.launch({
		args: ["--disable-webgl", "--disable-gpu"],
	});
	try {
		const ctx = await browser.newContext({
			viewport: { width: 1310, height: 930 },
			offline: true,
		});
		const p = await ctx.newPage();
		p.on("request", (req) => {
			if (!req.url().startsWith("file:") && !req.url().startsWith("data:"))
				errors.push("external resource");
		});
		p.on("pageerror", (e) => errors.push(e.message));
		p.on("console", (m) => {
			if (m.type() === "error") errors.push(m.text().slice(0, 128));
		});
		await p.goto(pathToFileURL(resolve(process.argv[2])).href);
		console.log(await p.evaluate(inspect));
		assert.deepEqual(errors, []);
		for (const width of [320, 375, 412, 768, 1024, 1366]) {
			await p.setViewportSize({ width, height: 851 });
			for (const tab of ["home", "search", "open", "design", "method"]) {
				if (width <= 490 && tab === "home") await p.locator(".brand").click();
				else await p.locator('#nav [data-tab="' + tab + '"]').click();
				if (tab === "design") await p.locator("#reveal").click();
				assert.equal(
					await p.evaluate(() => document.documentElement.scrollWidth),
					width,
					String(width) + " overflow on " + tab,
				);
			}
		}
		assert.deepEqual(errors, []);
		await p.emulateMedia({ media: "print" });
		const dims = await p
			.locator(".sheet")
			.evaluateAll((es) => es.map((e) => [e.offsetHeight, e.scrollWidth]));
		assert.equal(dims.length, 6);
		for (const [h, w] of dims)
			assert(h <= 1123 && w <= 795, JSON.stringify(dims));
		if (process.argv[3])
			await p.pdf({
				path: process.argv[3],
				preferCSSPageSize: true,
				printBackground: true,
				tagged: true,
			});
		console.log(
			"Print dimensions",
			dims,
			"No unexpected requests, console or page errors.",
		);
	} finally {
		await browser.close();
	}
}
run().catch((e) => {
	console.error(e);
	process.exitCode = 1;
});
