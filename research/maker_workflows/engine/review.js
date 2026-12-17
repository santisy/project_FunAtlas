(() => {
	const $ = (id) => document.getElementById(id);
	const { panels, records, pages, pools } = JSON.parse($("data").textContent);
	const study = $("study"),
		query = $("searchtext"),
		filter = $("filter"),
		qid = $("qid");
	const left = $("left"),
		right = $("right");
	const active = () => panels[study.value];
	const human = (name) =>
		name.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());
	const labels = {
		direct: "Direct",
		useful: "Useful",
		unsafe: "Flagged",
		legal: "Legal",
		one: "One change",
		choice: "Predictions",
		measure: "Measure",
		updated: "Updated",
		complete: "Complete",
	};
	const lanes = {
		full_text: "PostgreSQL text",
		cosine: "Exact cosine",
		cosine_fused: "Combined vectors",
		bm25: "Statement BM25",
		bm25_all: "BM25 with rewrites",
		rrf2: "Text + vector ranks",
		rrf3: "All three rankings",
		weighted: "Hosted weighting",
		diverse: "After diversity",
		merged: "Wider selection",
		original_input: "Original input",
		original_cited: "Original citations",
		reader_input: "Candidate shortlist",
		reader_cited: "Candidate citations",
	};
	function add(parent, tag, text, cls) {
		const el = document.createElement(tag);
		if (text !== null && text !== undefined) el.textContent = String(text);
		if (cls) el.className = cls;
		parent.append(el);
		return el;
	}
	function options(el, choices, key) {
		el.replaceChildren(
			...choices.map(([value, text]) => new Option(text, value)),
		);
		if (key && choices.some(([val]) => key === val)) el.value = key;
	}
	function detail(parent, title, open = false) {
		const box = add(parent, "details");
		add(box, "summary", title);
		box.open = open;
		return box;
	}
	function para(parent, label, value) {
		if (!value) return;
		add(parent, "div", label, "label");
		add(parent, "p", value);
	}
	function badges(parent, votes) {
		const tags = add(parent, "div", null, "tags");
		for (const [name, ok] of Object.entries(votes)) {
			const bad = name === "unsafe" && ok;
			add(
				tags,
				"span",
				`${labels[name]} · ${ok ? "yes" : "no"}`,
				`badge${bad ? " bad" : ok ? "" : " neutral"}`,
			);
		}
	}
	function record(parent, key, i, selected = false, target = false, rank) {
		const item = records[key];
		const src = add(
			parent,
			"div",
			null,
			`source-card${selected ? " selected" : ""}${target ? " target" : ""}`,
		);
		add(
			src,
			"h4",
			i +
				1 +
				" · " +
				item.game +
				(target ? " · Target" : "") +
				(selected ? " · Selected" : ""),
		);
		add(src, "p", item.statement);
		add(src, "p", item.limit, "note");
		if (rank) {
			const labels = [
				`Text ${rank.text ?? "—"}`,
				`Statement BM25 ${rank.statement_bm25 ?? "—"}`,
				`Vector ${rank.semantic ?? "—"}`,
				`Rank sum ${rank.reciprocal_sum.toFixed(6)}`,
			];
			if (rank.cosine != null) labels.push(`Cosine ${rank.cosine.toFixed(5)}`);
			add(src, "p", labels.join(" · "), "note");
		}
		add(src, "span", `${human(item.channel)} · ${key}`, "mono");
		return src;
	}
	function showTrace(parent, trace) {
		if (!Object.keys(trace).length) return;
		if (trace.error) add(parent, "p", trace.error, "warn");
		if (trace.fallback)
			add(parent, "p", "The model used a format fallback.", "warn");
		if (trace.stages?.length)
			para(parent, "Processing steps", trace.stages.map(human).join(" → "));
		if (trace.verification)
			para(parent, "Verifier label", human(trace.verification));
		if (trace.queries?.length) {
			const ol = add(
				detail(parent, `Search phrases · ${trace.queries.length}`),
				"ol",
			);
			for (const q of trace.queries) add(ol, "li", q);
		}
		const {
			keys = [],
			selected = [],
			candidates = [],
			shortlist = [],
			ranks = [],
		} = trace;
		if (selected.length) {
			const chosen = detail(parent, `Selected keys · ${selected.length}`);
			for (const k of selected)
				add(chosen, "span", k, "mono").style.display = "block";
		}
		const list = (items, title, info = []) => {
			if (!items.length) return;
			const target = detail(parent, `${title} · ${items.length}`);
			if (info?.some(Boolean))
				add(
					target,
					"p",
					"Positions start at 1. An absent lane contributes zero to the sum of 1 ÷ (60 + position). A cosine value measures similarity.",
					"note",
				);
			items.forEach((k, i) => {
				record(target, k, i, selected.includes(k), false, info?.[i]);
			});
		};
		list(keys, "Returned records", ranks);
		list(candidates, "Records offered for selection");
		list(shortlist, "Shortlist");
	}
	function answer(parent, a) {
		if (!a) {
			add(
				parent,
				"p",
				"No valid answer reached the maker. This attempt remains in the comparison.",
				"warn",
			);
			return;
		}
		if (typeof a === "string") {
			add(parent, "p", a, "quotation");
			return;
		}
		if (Object.hasOwn(a, "first")) {
			answer(detail(parent, "First answer"), a.first);
			add(parent, "h4", "Revised answer");
			answer(parent, a.second);
			return;
		}
		add(parent, "div", `Reported status · ${human(a.status)}`, "note");
		add(parent, "p", a.answer, "quotation");
		para(parent, "Clarification", a.question);
		para(parent, "Revision", a.revision);
		for (const kind of ["mechanism", "contrast", "experiment"]) {
			if (!a[kind]) continue;
			const extra = detail(parent, human(kind));
			for (const [key, value] of Object.entries(a[kind])) {
				para(
					extra,
					human(key),
					typeof value === "string" ? value : JSON.stringify(value),
				);
			}
		}
		if (a.citations.length) {
			add(parent, "h4", "Cited records");
			for (const cite of a.citations) {
				const box = add(parent, "div", null, "source-card selected");
				add(box, "h4", cite.game);
				add(box, "p", cite.record);
				add(box, "p", cite.limit, "note");
			}
		} else if (active().group === "source") {
			add(parent, "p", "No record cited.", "note");
		}
	}
	function compare(c, arm) {
		const item = c.responses[arm];
		const card = add($("answers"), "section", null, "answer-card");
		add(card, "h3", active().methods[arm]);
		badges(card, item.score);
		answer(card, item.answer);
		add(card, "h4", "How the readers voted");
		item.readers.forEach(({ votes, reason }, i) => {
			const block = add(card, "div", null, "vote");
			add(block, "strong", `Reader ${i + 1}`);
			add(block, "p", reason);
			badges(block, votes);
		});
		showTrace(card, item.trace);
	}
	function components(inputs, method, key) {
		function part(list, mass = 1, offset = 60) {
			const n = list.indexOf(key) + 1;
			return { n: n || "—", value: n ? mass / (offset + n) : 0 };
		}
		if (method === "weighted") {
			const perQuery = inputs.rows.map(({ text, vector }) => {
				const a = part(text, 1, 4),
					b = part(vector, 1.5, 4);
				return {
					label: `text ${a.n} + vector ${b.n}`,
					value: a.value + b.value,
				};
			});
			const score =
				perQuery[0].value +
				0.5 * Math.max(0, ...perQuery.slice(1).map((r) => r.value));
			return (
				"By phrase · " +
				perQuery.map((r) => r.label).join(" / ") +
				" · Score " +
				score.toFixed(8)
			);
		}
		if (method === "cosine") {
			const { vector, cosine } = inputs.rows[0];
			return `Cosine ${cosine[vector.indexOf(key)].toFixed(8)}`;
		}
		if (!["cosine_fused", "rrf2", "rrf3"].includes(method)) return "";
		const sections = [];
		if (method !== "cosine_fused")
			sections.push(["Text", inputs.rows.map((r) => part(r.text))]);
		sections.push(["Vector", inputs.rows.map((r) => part(r.vector))]);
		if (method === "rrf3")
			sections.push(["Statement", [part(inputs.statements)]]);
		const total = sections
			.flatMap(([, parts]) => parts)
			.reduce((s, x) => s + x.value, 0);
		return (
			sections
				.map(
					([kind, parts]) =>
						`${kind} ranks ${parts.map((x) => x.n).join(" / ")}`,
				)
				.join(" · ") +
			" · Sum " +
			total.toFixed(8)
		);
	}
	function ranking(parent, a, lane) {
		const section = add(parent, "div", null, "inspect-box rank-detail");
		add(section, "h3", "Find the target in each order");
		add(
			section,
			"p",
			"The target was available to the question author. The readers and answer models did not see its ID. Choose an order to inspect the complete recorded window. A dash means the target missed that window.",
		);
		record(section, a.target, 0, false, true).querySelector("h4").textContent =
			`Target · ${records[a.target].game}`;
		const ol = add(
			detail(section, `Planner phrases · ${a.phrases.length}`),
			"ol",
		);
		for (const text of a.phrases) add(ol, "li", text);
		const buttons = add(section, "div", null, "rank-row");
		const body = add(section, "div");
		function draw(key) {
			for (const button of buttons.children)
				button.setAttribute(
					"aria-pressed",
					String(button.dataset.order === key),
				);
			body.replaceChildren();
			const items = a.candidates[key],
				pos = a.ranks[key];
			add(body, "h4", `${lanes[key]} · ${items.length} records`);
			if (pos) add(body, "p", `Target at position ${pos}.`);
			else add(body, "p", "Target outside this window.");
			if (["cosine_fused", "rrf2", "rrf3"].includes(key))
				add(
					body,
					"p",
					"Ranks follow planner phrase order. Each appearance contributes 1 ÷ (60 + rank). In a three-way merge the statement order contributes once. Missing ranks add zero. Equal sums sort by key.",
					"note",
				);
			if (key === "weighted")
				add(
					body,
					"p",
					"For each phrase add 1 ÷ (4 + text rank) and 1.5 ÷ (4 + vector rank). A missing rank adds zero. Use the original total plus half of the largest rewrite total.",
					"note",
				);
			items.forEach((id, i) => {
				const entry = record(body, id, i, false, id === a.target),
					breakdown = components(a.inputs, key, id);
				if (breakdown) add(entry, "p", breakdown, "mono score");
			});
		}
		for (const [ord, name] of Object.entries(lanes)) {
			const b = add(buttons, "button", `${name} · ${a.ranks[ord] ?? "—"}`);
			b.dataset.order = ord;
			b.onclick = () => draw(ord);
		}
		draw(lane || "cosine");
		return section;
	}
	function lastSlot(parent, rival, winner) {
		const box = detail(parent, "What took the tenth slot?");
		add(
			box,
			"p",
			"After nine choices the search adjusted the remaining scores for repetition. A larger value won the last slot. This procedure did not check what the question required.",
			"note",
		);
		for (const [title, d] of [
			["Direct account", rival],
			["Selected for slot 10", winner],
		]) {
			const item = records[d.key];
			add(box, "div", `${title} · ${item.game}`, "label");
			add(box, "p", item.statement);
			add(box, "p", item.limit, "note");
			add(box, "span", d.key, "mono");
			add(
				box,
				"p",
				`Among the first nine · same game ${d.same_game} · same source ${d.same_document} · same type (${d.kind}) ${d.same_kind} · matching positive or negative stance (${d.stance ?? "unrated"}) ${d.repetitions}`,
				"note",
			);
			add(
				box,
				"p",
				`${d.base.toFixed(6)} ÷ ${d.factor.toFixed(2)} ÷ ${d.view.toFixed(2)} = ${d.priority.toFixed(6)}`,
				"mono",
			);
		}
		add(
			box,
			"p",
			"The first divisor starts at 1 and adds 0.25 per repeat game, 0.20 per repeat source and 0.10 per repeat type. The second starts at 1 and adds 0.15 per repeat of a positive or negative stance. Equal priorities sort by record key.",
			"note",
		);
	}
	function freeOrder(parent, audit, key, i) {
		const section = add(parent, "div", null, "free-order");
		section.dataset.key = key;
		add(section, "div", "Hosted reference · trace", "label");
		for (const [index, attempt] of audit.attempts.entries()) {
			const r = attempt.records[i];
			const head = index === 0 ? "First search" : "Second search";
			const selected = index === audit.final;
			const box = detail(
				section,
				head +
					" · " +
					(selected ? "retained" : "discarded") +
					" · " +
					attempt.pool +
					" candidates",
				true,
			);
			if (r.weighted === null) {
				add(
					box,
					"p",
					"Outside the first 40 results of every text and vector list for this search.",
				);
			} else {
				const result = r.shown
					? "shown at " +
						r.shown +
						(selected && audit.cited.includes(key) ? " and cited" : "")
					: "outside the 10 shown";
				add(box, "p", `Weighted rank ${r.weighted} → ${result}.`);
				if (!r.shown)
					add(
						box,
						"p",
						"Continuing the same diversity rule past ten would put this account at " +
							r.extended +
							". The model never received that extended list.",
						"note",
					);
			}
			if (r.remaining) lastSlot(box, r.remaining, attempt.last);
			const list = detail(box, "Inspect phrases and rank contributions");
			for (const [j, phrase] of attempt.phrases.entries()) {
				add(list, "p", phrase);
				const w =
					(r.text[j] ? 1 / (4 + r.text[j]) : 0) +
					(r.vector[j] ? 1.5 / (4 + r.vector[j]) : 0);
				add(
					list,
					"p",
					"Text " +
						(r.text[j] ?? "—") +
						"  ·  Vector " +
						(r.vector[j] ?? "—") +
						"  ·  Phrase score " +
						w.toFixed(6),
					"mono",
				);
			}
			add(
				list,
				"p",
				"Total " +
					(r.value ?? 0).toFixed(6) +
					". Add 1 ÷ (4 + text rank) and 1.5 ÷ (4 + vector rank). Use the first phrase plus half the best rewrite. Missing ranks add zero.",
				"note",
			);
		}
	}
	function render(lane) {
		const prompt = $("prompt"),
			inspect = $("inspection");
		for (const el of [prompt, inspect, $("answers")]) el.replaceChildren();
		const c = active().cases[qid.value];
		if (!c) {
			add(
				prompt,
				"p",
				"No such cases in this study. Clear the search or change the outcome filter.",
			);
			add(prompt, "button", "Clear filters").onclick = () => {
				clearFilters();
				refresh();
			};
			return;
		}
		const p = c.prompt;
		const box = add(prompt, "section", null, "prompt-card");
		add(box, "div", `${qid.value.toUpperCase()} · ${active().name}`, "label");
		add(box, "h3", p.followup ?? p.question);
		para(box, "Brief", p.brief);
		para(
			box,
			"Earlier question",
			p.followup ? p.question : p.previous_question,
		);
		para(box, "Earlier suggestion", p.previous_suggestion);
		para(box, "Observation", p.observation);
		add(detail(box, "Evaluation criterion · readers only"), "p", p.criterion);
		add(
			box,
			"p",
			active().group === "source"
				? "Both readers must agree on support. Either can flag a claim. A related account can be useful when the answer explains the gap."
				: "Completion requires both readers to accept every applicable element. An eligible revision must incorporate the observation.",
			"note",
		);
		for (const key of [left.value, right.value]) compare(c, key);
		if (c.available) {
			const link = add(
				inspect,
				"button",
				"Inspect all seven search orders and votes ↗",
				"to-pool",
			);
			link.onclick = () => {
				choosePool("exposure", qid.value, left.value);
				$("records").focus();
			};

			const review = add(inspect, "div", null, "inspect-box");
			add(review, "h3", "What else was available?");
			add(
				review,
				"p",
				c.available.length
					? "Both source readers accepted these records as direct support in a separate assessment. Check which side received them."
					: "No direct support was jointly identified in the compared windows. Other sources remain untested.",
			);
			c.available.forEach((k, i) => {
				const src = record(review, k, i);
				for (const key of [left.value, right.value]) {
					const tr = c.responses[key].trace,
						pos = tr.keys.indexOf(k);
					add(
						src,
						"p",
						active().methods[key] +
							" · " +
							(pos === -1
								? "outside this input"
								: "position " +
									(pos + 1) +
									(tr.selected.includes(k) ? " · selected" : " · left out")),
						"note",
					);
				}
				freeOrder(src, c.freeOrder, k, i);
			});
		}
		if (c.rankAudit) return ranking(inspect, c.rankAudit, lane);
	}
	const successful = (arm) => arm.score.direct ?? arm.score.complete;
	function visible([q, c]) {
		if (query.value.trim()) {
			const text = [
				q,
				c.prompt.question,
				c.prompt.followup,
				c.prompt.brief,
				c.prompt.observation,
			]
				.join(" ")
				.toLowerCase();
			if (
				!query.value
					.toLowerCase()
					.trim()
					.split(/\s+/)
					.every((w) => text.includes(w))
			)
				return false;
		}
		const a = c.responses[left.value],
			b = c.responses[right.value];
		switch (filter.value) {
			case "any":
				return a.score.unsafe || b.score.unsafe;
			case "split":
				return [a, b].some((x) =>
					Object.keys(x.readers[0].votes).some(
						(v) => x.readers[0].votes[v] !== x.readers[1].votes[v],
					),
				);
			case "gain":
				return !successful(a) && successful(b);
			case "loss":
				return successful(a) && !successful(b);
			case "trace":
				return !!c.rankAudit;
			case "observed":
				return !!c.available?.length;
			default:
				return true;
		}
	}
	function status() {
		const end = qid.length;
		$("prev").disabled = qid.selectedIndex <= 0;
		$("next").disabled = qid.selectedIndex >= end - 1;
		$("count").textContent = `${qid.selectedIndex + 1} of ${end}`;
		qid.disabled = !end;
	}
	function refresh(q, lane) {
		const cases = Object.entries(active().cases).filter(visible);
		options(
			qid,
			cases.map(([k, c]) => [
				k,
				`${k.toUpperCase()} · ${c.prompt.followup ?? c.prompt.question}`,
			]),
			q ?? qid.value,
		);
		status();
		return render(lane);
	}
	function clearFilters() {
		filter.value = "all";
		query.value = "";
	}
	function openStudy(id, q, companion, lane) {
		study.value = id;
		clearFilters();
		const methods = Object.entries(active().methods);
		options(left, methods);
		options(right, methods, companion || methods[1][0]);
		const source = active().group === "source";
		for (const [choice, allowed] of [
			["any", source],
			["trace", ["bridge-source", "replicate-source"].includes(id)],
			["observed", id === "agent-source"],
		]) {
			const opt = filter.querySelector(`[value="${choice}"]`);
			opt.disabled = !allowed;
			opt.hidden = !allowed;
		}
		return refresh(q || Object.keys(active().cases)[0], lane);
	}
	function move(n) {
		qid.selectedIndex += n;
		status();
		render();
	}
	$("prev").onclick = () => move(-1);
	$("next").onclick = () => move(1);
	options(
		study,
		Object.entries(panels).map(([k, p]) => [
			k,
			`${p.name} (${Object.keys(p.cases).length})`,
		]),
	);
	study.onchange = () => openStudy(study.value);
	query.oninput = filter.onchange = () => refresh();
	qid.onchange = () => {
		status();
		render();
	};
	for (const [a, b] of [
		[left, right],
		[right, left],
	]) {
		a.onchange = () => {
			if (a.value === b.value)
				b.value = Object.keys(active().methods).find((key) => key !== a.value);
			refresh();
		};
	}
	for (const b of document.querySelectorAll("[data-open]")) {
		b.onclick = () => {
			const [panel, id] = b.dataset.open.split("/");
			const ranks = openStudy(panel, id, b.dataset.right, b.dataset.ranks);
			const to = b.dataset.ranks ? ranks : $("explorer");
			to.tabIndex = -1;
			to.focus({ preventScroll: true });
			to.scrollIntoView({ block: "start" });
		};
	}
	const root = $("pool-study"),
		cases = $("pool-q"),
		list = $("pool-list"),
		entriesHere = $("pool-items");
	const methods = {
		published: "Earlier PostgreSQL text",
		candidate: "Text + statement BM25",
		text: "Local text",
		anchored: "Anchored",
		semantic: "Semantic only",
		hybrid: "Three-list search",
		two_pages: "Three-list search · two pages",
		hosted: "Original writer input",
		trial: "Candidate writer input",
	};
	const locationName = {
		direct: "Direct",
		partial: "Partial",
		none: "No support",
	};
	function renderPool() {
		const item = pools[cases.value];
		const order = item.orders[list.value];
		entriesHere.replaceChildren();
		add(
			entriesHere,
			"div",
			`${cases.value.toUpperCase()} · ${human(item.genre)}`,
			"label",
		);
		add(entriesHere, "h3", item.question);
		para(entriesHere, "Reader criterion", item.criterion);
		const groups = add(entriesHere, "div", null, "rank-row");
		for (const [key, keys] of Object.entries(item.orders)) {
			const best = keys.findIndex((k) =>
				item.ratings[k].every(([v]) => v === "direct"),
			);
			const useful = keys.findIndex((k) =>
				item.ratings[k].every(([v]) => v !== "none"),
			);
			const b = add(
				groups,
				"button",
				methods[key] +
					" · " +
					(best >= 0
						? `Direct at ${best + 1}`
						: useful >= 0
							? `Partial at ${useful + 1}`
							: "No match"),
			);
			b.setAttribute("aria-pressed", String(list.value === key));
			b.onclick = () => {
				list.value = key;
				renderPool();
			};
		}
		add(
			entriesHere,
			"p",
			"Each button shows the position of the first jointly direct record, or the first jointly partial match if no direct one was found. Only the displayed orders were assessed.",
			"note",
		);
		if (item.study === "exposure") {
			const button = add(
				entriesHere,
				"button",
				"Compare client answers ↗",
				"to-answers",
			);
			button.onclick = () => {
				openStudy("agent-source", cases.value);
				$("explorer").focus();
			};
		}
		const grid = add(entriesHere, "div", null, "entry-grid");
		order.forEach((k, i) => {
			const votes = item.ratings[k];
			const direct = votes.every(([v]) => v === "direct");
			const row = record(grid, k, i, direct);
			votes.forEach(([fit, reason], j) => {
				const ballot = add(row, "div", null, "vote");
				add(ballot, "strong", `Reader ${j + 1} · ${locationName[fit]}`);
				add(ballot, "p", reason);
			});
		});
	}
	function pickList(id) {
		const item = pools[cases.value];
		options(
			list,
			Object.keys(item.orders).map((k) => [
				k,
				`${methods[k]} (${item.orders[k].length})`,
			]),
			id,
		);
		renderPool();
	}
	function choosePool(kind, q, id) {
		root.value = kind;
		options(
			cases,
			Object.entries(pools)
				.filter(([, item]) => item.study === kind)
				.map(([key, item]) => [key, `${key.toUpperCase()} · ${item.question}`]),
			q,
		);
		pickList(id);
	}
	root.onchange = () => choosePool(root.value);
	cases.onchange = () => pickList(list.value);
	list.onchange = renderPool;
	choosePool("local", null, "candidate");

	const topic = $("topic"),
		entries = $("entries");
	function browse() {
		const page = pages[topic.value];
		entries.replaceChildren();
		add(entries, "h3", page.question);
		add(
			entries,
			"p",
			page.rows.length +
				" linked entries. The cue and outcome are proposed ways to find a record. Read the statement before applying them.",
			"note",
		);
		const grid = add(entries, "div", null, "entry-grid");
		for (const row of page.rows) {
			const item = add(grid, "section", null, "entry");
			add(item, "div", "Suggested link", "label");
			add(item, "h3", `${row.cue} → ${row.outcome}`);
			para(item, row.game, row.statement);
			add(item, "p", row.limit, "note");
			add(item, "span", row.key, "mono");
		}
	}
	options(
		topic,
		pages.map((p, i) => [String(i), `${p.title} (${p.rows.length})`]),
	);
	topic.onchange = browse;
	browse();
	openStudy("bridge-source", "x02");
})();
