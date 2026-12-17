// Exercise every panel, every alternative order and every source-to-answer link offline.
const { chromium } = require("playwright");
const { strict: assert } = require("node:assert");
const { resolve } = require("node:path");
const { pathToFileURL } = require("node:url");
const file = resolve(process.argv[2] || "dist/FunAtlas-Engine-Review.html");
const pdf = process.argv[3];
async function check(page) {
	return page.evaluate(() => {
		const $ = (id) => document.getElementById(id);
		const { panels, records, pools, pages } = JSON.parse($("data").textContent);
		function select(name, k) {
			const el = $(name);
			el.value = String(k);
			if (el.value !== String(k)) throw new Error(`Unknown option ${k}`);
			el.dispatchEvent(new Event("change"));
		}
		function ensure(ok, reason) {
			if (!ok) throw new Error(reason);
		}
		const result = {
			panels: 0,
			cases: 0,
			answers: 0,
			ranks: 0,
			traces: 0,
			orders: 0,
			records: 0,
			pages: 0,
		};
		for (const [panel, study] of Object.entries(panels)) {
			select("study", panel);
			result.panels++;
			ensure(
				$("qid").options.length === Object.keys(study.cases).length,
				"Question list",
			);
			const methods = Object.keys(study.methods);
			for (const [q, item] of Object.entries(study.cases)) {
				select("qid", q);
				const prompt = $("prompt").textContent;
				ensure(
					prompt.includes(item.prompt.question) &&
						prompt.includes(item.prompt.criterion),
					`${panel}/${q}`,
				);
				for (let i = 0; i < methods.length; i += 2) {
					select("left", methods[i]);
					select("right", methods[(i + 1) % methods.length]);
					const nodes = $("answers").querySelectorAll(".answer-card");
					ensure(
						nodes.length === 2 && $("left").value !== $("right").value,
						"Pair",
					);
					for (const [j, key] of [methods[i], methods[i + 1]].entries()) {
						if (!key) continue;
						const data = item.responses[key],
							text = nodes[j].textContent;
						ensure(text.includes(study.methods[key]), "Method");
						for (const reader of data.readers)
							ensure(text.includes(reader.reason), "Reader reason");
						const a = data.answer;
						for (const output of a && a.first !== undefined
							? [a.first, a.second]
							: [a]) {
							const given =
								typeof output === "string" ? output : output?.answer;
							ensure(!given || text.includes(given), "Wrong answer");
							for (const c of output?.citations || [])
								ensure(
									text.includes(c.record) && text.includes(c.limit),
									"Bad citation",
								);
						}
						for (const name of [
							"keys",
							"candidates",
							"shortlist",
							"selected",
						]) {
							for (const k of data.trace[name] || [])
								ensure(text.includes(k), `Missing key ${k}`);
						}
						result.answers++;
					}
				}
				if (item.freeOrder) {
					const nodes = $("inspection").querySelectorAll(".free-order");
					ensure(
						nodes.length === item.available.length,
						"Missing free-question trace",
					);
					for (const [i, k] of item.available.entries()) {
						const node = nodes[i];
						ensure(node.dataset.key === k, "Wrong trace");
						const boxes = node.querySelectorAll(":scope > details");
						ensure(
							boxes.length === item.freeOrder.attempts.length,
							"Wrong search count",
						);
						for (const [a, attempt] of item.freeOrder.attempts.entries()) {
							const record = attempt.records[i],
								text = boxes[a].textContent;
							ensure(
								record.key === k &&
									attempt.phrases.every((p) => text.includes(p)),
								"Wrong phrase",
							);
							ensure(
								text.includes(
									record.weighted === null
										? "Outside the first 40"
										: `Weighted rank ${record.weighted} →`,
								),
								"Wrong weighted order",
							);
							if (record.weighted !== null)
								ensure(
									text.includes(
										record.shown
											? `shown at ${record.shown}`
											: `at ${record.extended}.`,
									),
									"Wrong writer input",
								);
							ensure(
								text.includes((record.value ?? 0).toFixed(6)),
								"Wrong phrase total",
							);
							if (record.remaining) {
								const winner = attempt.last;
								ensure(
									text.includes(winner.key) &&
										text.includes(records[winner.key].statement),
									"Wrong tenth record",
								);
								for (const c of [winner, record.remaining]) {
									const priority =
										c.base /
										(1 +
											0.25 * c.same_game +
											0.2 * c.same_document +
											0.1 * c.same_kind) /
										(1 + 0.15 * c.repetitions);
									ensure(text.includes(priority.toFixed(6)), "Wrong priority");
								}
							}
							result.traces++;
						}
					}
				}
				if (item.rankAudit) {
					const box = $("inspection");
					const buttons = box.querySelectorAll("button[data-order]");
					ensure(
						buttons.length === Object.keys(item.rankAudit.candidates).length,
						"Order count",
					);
					for (const b of buttons) {
						b.click();
						const ord = b.dataset.order,
							rows = box.querySelectorAll(
								".rank-detail>div:last-child .source-card",
							);
						const list = item.rankAudit.candidates[ord];
						ensure(rows.length === list.length, "Rank window");
						for (const [i, key] of list.entries())
							ensure(
								rows[i].textContent.includes(key) &&
									rows[i].classList.contains("target") ===
										(item.rankAudit.target === key),
								"Position",
							);
						result.ranks++;
					}
				}
				result.cases++;
			}
			for (const opt of $("filter").options) {
				if (opt.disabled) continue;
				select("filter", opt.value);
				ensure(
					$("qid").length > 0 || $("prompt").querySelector("button"),
					"Missing empty state",
				);
			}
			select("filter", "all");
			$("searchtext").value = "missing-search-xxxxxxx";
			$("searchtext").dispatchEvent(new Event("input"));
			ensure(
				$("qid").length === 0 && $("next").disabled && $("prev").disabled,
				"Missing empty state",
			);
			$("prompt").querySelector("button").click();
			ensure($("qid").length === Object.keys(study.cases).length, "Clear");
			$("next").click();
			ensure($("qid").selectedIndex === 1, "Next");
			$("prev").click();
			ensure($("qid").selectedIndex === 0, "Previous");
		}
		for (const [q, entry] of Object.entries(pools)) {
			select("pool-study", entry.study);
			select("pool-q", q);
			for (const [lane, order] of Object.entries(entry.orders)) {
				select("pool-list", lane);
				const rows = Array.from(
					$("pool-items").querySelectorAll(".source-card"),
				);
				ensure(rows.length === order.length, "Pool length");
				for (const [i, key] of order.entries()) {
					const txt = rows[i].textContent;
					ensure(
						txt.includes(records[key].statement) && txt.includes(key),
						"Wrong record",
					);
					for (const [, reason] of entry.ratings[key])
						ensure(txt.includes(reason), "Missing vote");
					result.records++;
				}
				result.orders++;
			}
			if (entry.study === "exposure") {
				document.querySelector(".to-answers").click();
				ensure($("qid").value === q, "Answer link");
				document.querySelector(".to-pool").click();
				ensure($("pool-q").value === q, "Record link");
			}
		}
		for (const [i, x] of pages.entries()) {
			select("topic", i);
			ensure($("entries").textContent.includes(x.question), "Wrong topic");
			for (const r of x.rows)
				ensure(
					$("entries").textContent.includes(r.statement),
					"Missing record",
				);
			result.pages++;
		}
		for (const b of document.querySelectorAll("[data-open]")) {
			b.click();
			ensure(
				`${$("study").value}/${$("qid").value}` === b.dataset.open,
				"Invalid link",
			);
			if (b.dataset.right)
				ensure($("right").value === b.dataset.right, "Wrong reference");
			if (b.dataset.ranks)
				ensure(
					document.querySelector("[data-order][aria-pressed=true]").dataset
						.order === b.dataset.ranks,
					"Wrong list",
				);
		}
		for (const link of document.querySelectorAll("a"))
			ensure(link.hash && $(link.hash.slice(1)), "External link");
		return result;
	});
}

(async () => {
	const b = await chromium.launch({
		args: ["--disable-gpu", "--disable-webgl"],
	});
	const errors = [];
	try {
		const p = await b.newPage({
			viewport: { width: 1280, height: 1024 },
			offline: true,
		});
		p.on("pageerror", (e) => errors.push(String(e)));
		p.on("console", (e) => {
			if (e.type() === "error") errors.push(e.text().slice(0, 150));
		});
		p.on("request", (r) => {
			if (!r.url().startsWith("file:") && !r.url().startsWith("data:"))
				errors.push("External request");
		});
		await p.goto(pathToFileURL(file).href);
		const result = await check(p);
		assert.equal(result.panels, 18);
		assert.equal(result.cases, 530);
		assert.equal(result.ranks, 36 * 14);
		assert.equal(result.traces, 28);
		assert.equal(result.orders, 48 * 2 + 42 * 7);
		assert.equal(result.pages, 27);
		console.log("Rendered and checked", result);
		for (const w of [1280, 810, 390, 320]) {
			await p.setViewportSize({ width: w, height: 1024 });
			await p.locator("button[data-open='agent-source/n05']").click();
			await p.locator(".free-order details").evaluateAll((items) =>
				items.forEach((d) => {
					d.open = true;
				}),
			);
			const retry = await p.locator(".free-order").first().textContent();
			assert.match(retry, /Weighted rank 10 → outside/);
			assert.match(retry, /at 15\./);
			assert(
				(await p.evaluate(() => document.documentElement.scrollWidth)) <= w,
				`Retry overflow at ${w}`,
			);
			await p.locator("button[data-open='agent-source/n08']").click();
			await p.locator("#answers details").evaluateAll((items) =>
				items.forEach((d) => {
					d.open = true;
				}),
			);
			await p.locator(".to-pool").click();
			await p.locator(".to-answers").click();
			const overflow = await p.evaluate(() => [
				document.documentElement.scrollWidth,
				...Array.from(document.querySelectorAll(".table")).map(
					(t) => t.scrollWidth - t.clientWidth,
				),
			]);
			assert.equal(overflow[0], w);
			assert(
				!overflow.slice(1).some((n) => n > 2),
				`Table wider than viewport ${w}`,
			);
		}
		await p.locator("button[data-open='bridge-source/t05']").click();
		const selected = await p
			.locator(".rank-detail>div:last-child .target .score")
			.textContent();
		assert.match(selected, /1 \/ — \/ — .*0\.01639344/);
		await p.locator('button[data-order="weighted"]').click();
		assert.match(
			await p
				.locator(".rank-detail>div:last-child .target .score")
				.textContent(),
			/0\.31351351/,
		);
		await p.emulateMedia({ media: "print" });
		const layout = await p.locator("article").evaluateAll((items) =>
			items.map((a) => {
				const footer = a.querySelector("footer");
				let prev = footer.previousElementSibling;
				while (prev.offsetHeight === 0) prev = prev.previousElementSibling;
				return [
					footer.offsetTop - prev.offsetTop - prev.offsetHeight,
					a.scrollWidth - a.clientWidth,
					a.scrollHeight - a.clientHeight,
				];
			}),
		);
		assert(
			layout.length === 6 &&
				layout.every(([gap, x, y]) => gap >= 8 && x === 0 && y <= 1),
			JSON.stringify(layout),
		);
		const bytes = await p.pdf({
			path: pdf,
			preferCSSPageSize: true,
			printBackground: true,
			tagged: true,
		});
		assert.equal(bytes.toString("binary").match(/\/Type \/Page\b/g).length, 6);
		assert.deepEqual(errors, []);
		console.log(
			"No outbound requests or browser errors. Four widths, six A4 pages.",
		);
	} finally {
		await b.close();
	}
})().catch((e) => {
	console.error(e);
	process.exitCode = 1;
});
