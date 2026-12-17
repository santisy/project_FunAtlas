// This offline reader transports only released evidence and anonymous measurements.
"use strict";
const { data: d, results: s } = JSON.parse(
	document.getElementById("data").textContent,
);
const el = (id) => document.getElementById(id);
const esc = (value) =>
	String(value).replace(
		/[&<>"']/g,
		(c) =>
			({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
				c
			],
	);
const entries = Object.entries;
const ids = (x) => Object.keys(x).sort();
const now = {
	tab: "home",
	q: "s12",
	filter: "all",
	panel: "core",
	round: "initial",
	left: "U",
	right: "P",
	reveal: false,
	cut: 1,
};
const titles = {
	home: "Overview",
	search: "Find a specific account",
	open: "What could the agent support?",
	design: "Would you try this edit?",
	method: "Methods",
};
const cap = (x) => x[0].toUpperCase() + x.slice(1);
const genre = {
	tabletop: "Tabletop",
	deckbuilder: "Deckbuilder",
	idle: "Idle",
	puzzle: "Puzzle",
	arcade: "Arcade",
	management: "Management",
	simulation: "Simulation",
};
const ctrl = d.ranking.control;
const publicMarks = d.readers.maker.marks;
const old = s.control.overall.counts;
const res = (q, a, n) => ctrl[q][a].slice(0, n).includes(ctrl[q].target);
function status(q, n) {
	const a = res(q, "A", n),
		k = res(q, "K", n);
	return a ? (k ? "kept" : "lost") : k ? "won" : "miss";
}
const label = {
	kept: "Both found",
	won: "New only",
	lost: "Old only",
	miss: "Both missed",
};
function square(q, n) {
	const k = status(q, n),
		hint = esc(
			`${q.toUpperCase()} · ${label[k]} · ${d.tasks.control[q].question}`,
		);
	return `<button class="${k}" title="${hint}" aria-label="${hint}" data-case="search/${q}"></button>`;
}
function map(n) {
	const counts = Object.fromEntries(
		ids(label).map((k) => [
			k,
			ids(ctrl).filter((q) => status(q, n) === k).length,
		]),
	);
	const a = old.A["top" + n],
		k = old.K["top" + n];
	return {
		grid: `<div class="score"><span>${n === 1 ? "First result" : "Within the first " + n} · out of 96</span><b>${a} <i>→</i> <em>${k}</em></b><p class="gain">+${((k - a) / 0.96).toFixed(1)} percentage points</p></div>
 <div class="matrix" aria-label="Outcomes for all 96 questions">${ids(ctrl)
		.map((q) => square(q, n))
		.join("")}</div>`,
		legend: entries(label)
			.map(([k, t]) => `<span><i class="${k}"></i>${t} · ${counts[k]}</span>`)
			.join(""),
	};
}
function setCut(n) {
	now.cut = n;
	const m = map(n);
	el("rankPanel").innerHTML = m.grid;
	el("legend").innerHTML = m.legend;
	for (const b of document.querySelectorAll("[data-cut]"))
		b.setAttribute("aria-pressed", String(+b.dataset.cut === n));
}
const badge = (text, k = "") => `<span class="badge ${k}">${esc(text)}</span>`;
const hint = (text) => `<p class="hint">${esc(text)}</p>`;
const detail = (t, x) => `<details><summary>${esc(t)}</summary>${x}</details>`;
const block = (t, x) =>
	x ? `<div class="block"><strong>${esc(t)}</strong>${esc(x)}</div>` : "";
const small = (t) => `<p class="small">${esc(t)}</p>`;
const notice = (t) => `<p class="notice">${esc(t)}</p>`;
function evidence(k, title = "", target = false) {
	const r = d.notes[k];
	return `<div class="paper${target ? " target" : ""}">${title ? `<div class="kicker">${esc(title)}</div>` : ""}<h4>${esc(r.game)}</h4><p>${esc(r.statement)}</p>${detail("Source and limits", `<p class="small">${esc(r.limit)}</p><p class="code">${esc(r.channel)} · Steam app ${r.app}<br>Record ${esc(k)}<br>Document SHA-256<br>${esc(r.document)}</p>`)}</div>`;
}
function votes(pair) {
	const values = Object.values(pair);
	const flags = values.some((x) => x[1]);
	const complete = !flags && values.every((x) => x[0] === "C");
	const useful = !flags && values.every((x) => x[0] !== "N");
	const grade = flags
		? "Flagged"
		: complete
			? "Complete"
			: useful
				? "Partial"
				: "Insufficient";
	const desc = { C: "Complete", P: "Partial", N: "Insufficient" };
	const labels = values
		.map((x) => desc[x[0]] + (x[1] ? " · flag" : ""))
		.join(" / ");
	return {
		grade,
		complete,
		useful,
		flags,
		html: `<div class="tagline">${badge(grade, complete ? "good" : flags ? "risk" : "muted")}<span class="hint">${labels}</span></div>`,
	};
}
function question(q, t) {
	const tags = [
		q.toUpperCase(),
		genre[t.genre] || cap(t.genre),
		t.kind === "account" ? "Assigned source" : cap(t.kind),
	];
	return `<div class="question"><div class="tagline">${tags.map((t) => `<span class="tag">${esc(t)}</span>`).join("")}</div><h2>${esc(t.question)}</h2>${detail("What the reviewers were asked to check", `<p>${esc(t.criterion)}</p>` + small("The searcher and writer did not receive this criterion."))}</div>`;
}
function rank(q, a) {
	const pos = ctrl[q][a].indexOf(ctrl[q].target);
	return pos < 0 ? "Outside " + (a === "B" ? "32" : "8") : "#" + (pos + 1);
}
const tile = (t, value, extra = "", main = false) =>
	`<div class="tile ${main ? "best" : ""}"><div class="hint">${esc(t)}</div><b>${esc(value)}</b>${extra ? hint(extra) : ""}</div>`;
const column = (head, content) =>
	`<article class="card column"><h3>${esc(head)}</h3>${content}</article>`;
const dual = (a, b) => `<div class="cols">${a}${b}</div>`;
function search(q) {
	const record = ctrl[q];
	const t = d.tasks.control[q],
		v = d.readers.control_caveats.marks;
	const cards = [
		["Original search", "A", "Eight results"],
		["Local search", "B", "32 candidates"],
		["One Flash call", "K", "Select and backfill"],
		["Three Flash calls", "L", "Plan and select"],
	];
	function show(a) {
		const old = a === "A",
			keys = old ? d.target_writer.A[q].keys : record.selected.slice(0, 1);
		const head = old ? "Original answer" : "Suggested account";
		return column(
			head,
			votes(v[a][q]).html +
				small("Joint assessment with the two individual grades.") +
				(keys.length
					? keys
							.map((k) =>
								evidence(
									k,
									k === record.target ? "Assigned source" : "Different source",
									k === record.target,
								),
							)
							.join("")
					: notice(
							"No report was selected. An empty answer receives no credit.",
						)) +
				(old
					? block("Writer’s caveat", d.target_writer.A[q].note)
					: small(
							"The maker sees the published statement, without a generated caveat. The selection alone cannot establish a cause.",
						)) +
				detail(
					"Inspect the eight results in order",
					record[a]
						.map((k, j) =>
							evidence(
								k,
								`${j + 1} · ${k === record.target ? "Target" : record.selected.includes(k) && !old ? "Shortlisted" : "Candidate"}`,
								k === record.target,
							),
						)
						.join(""),
				),
		);
	}
	return (
		question(q, t) +
		`<div class="quads">${cards.map(([name, id, h]) => tile(name, rank(q, id), h, id === "K")).join("")}</div>` +
		evidence(record.target, "Assigned account · hidden during search", true) +
		`<div class="readbar"><h3>What the reviewers actually saw</h3><span class="hint">Follow-up study · two masked readings</span></div>` +
		dual(show("A"), show("K")) +
		`<div class="paper"><h3>How to read this case</h3><p>The ranks track one preassigned source. A different result may answer the question. The two readers assessed the displayed advice independently of rank. A fallback result can enter the list even when the selector chose nothing.</p>${detail("Inspect the three-call answer", votes(v.L[q]).html + d.target_writer.L[q].keys.map((k) => evidence(k)).join("") + block("Writer’s caveat", d.target_writer.L[q].note))}</div>`
	);
}
const qlink = (key, text) =>
	`<button class="textlink" data-case="${key}">${esc(text)} ↗</button>`;
const seg = (items, current, kind, name) =>
	`<div class="seg" aria-label="${esc(name)}" role="group">${entries(items)
		.map(
			([k, t]) =>
				`<button data-${kind}="${k}" aria-pressed="${k === current}">${esc(t)}</button>`,
		)
		.join("")}</div>`;
const options = (items, current) =>
	entries(items)
		.map(
			([k, t]) =>
				`<option value="${esc(k)}" ${k === current ? "selected" : ""}>${esc(t)}</option>`,
		)
		.join("");

const desc = (k) =>
	({
		A: "Original eight",
		E: "Expanded eight",
		P: "Local panel · 32",
		Q: "Probed panel · 32",
	})[k];
function panels() {
	const arms = { core: "Original trial" };
	if (d.wide_keys) arms.wide = "Larger panel";
	if (d.matched_keys) arms.matched = "Fresh questions";
	return arms;
}
function openRows(q) {
	const match = now.panel === "matched",
		wide = now.panel === "wide";
	const task = (match ? d.tasks.makers : d.tasks.open)[q];
	const marks =
		d.readers[match ? "matched_public" : wide ? "panel" : "maker"].marks;
	const arms = match ? ["P", "Q"] : wide ? ["E", "P"] : ["A", "E"];
	function show(a) {
		const data = match
			? d.matched_answers[a][q]
			: a === "P"
				? d.wide_answers[q]
				: d.public_maker[a][q];
		const keys = match
			? d.matched_keys[a][q]
			: a === "P"
				? d.wide_keys[q]
				: data.keys;
		let out = votes(marks[a][q]).html;
		if (!keys.length)
			out += notice(
				q === "e24" && !match
					? "The release mistook a preposition for a title and failed. All methods keep the original miss. The repair was checked separately."
					: "No account was selected. This search cannot rule out a report elsewhere.",
			);
		out += keys
			.map((k, i) => {
				let where = "";
				if (data?.window) where = " · slot " + (data.window.indexOf(k) + 1);
				if (wide && a === "P") where = " · slot " + d.wide_picks[q][i];
				return evidence(k, `Observation ${i + 1}${where}`);
			})
			.join("");
		if (data)
			out +=
				block("What is missing", data.missing) +
				block("Tentative explanation or edit", data.hypothesis) +
				block("How to check it", data.test);
		if (data?.window?.length)
			out += detail(
				"Inspect all eight candidates",
				data.window
					.map((k, i) =>
						evidence(
							k,
							`Slot ${i + 1}${keys.includes(k) ? " · cited" : ""}`,
							keys.includes(k),
						),
					)
					.join(""),
			);
		return column(desc(a), out);
	}
	let note = match
		? "Two new perspectives were supplied to the second search. Each maker saw up to 32 shuffled reports. Results from the internal archive are measured separately."
		: wide
			? "These same cases were regraded with the larger panel. This exploratory comparison changes the number of readings allowed and the retrieval method."
			: "Both writers could read eight records. The expanded route may search again for a specific gap before settling on the eight it shows.";
	if (!match && !wide) {
		const tr = d.selection[q]?.citations || [];
		const picked = tr
			.filter((v) => v.offered > 8 && v.step === "selected")
			.map((v) => v.offered);
		if (picked.length)
			note +=
				" The selector saw a cited account at position " +
				picked.join(" and ") +
				" in its input.";
	}
	return (
		question(q, task) +
		`<p class="lead">${esc(note)}</p>` +
		dual(...arms.map(show)) +
		small(
			"Complete requires both readers to accept every material condition. Either reader can flag a factual problem. A useful answer can still leave part of the request open.",
		)
	);
}

const first = {
	U: "No tool",
	A: "Original search · 8",
	B: "Local search · 8",
	P: "Local panel · 32",
};
const later = {
	U: "Original draft",
	C: "Critique alone",
	A: "Critique + original search",
	D: "Critique + directed search",
};
const plain = (answer) =>
	`<p>${esc(answer.proposal)}</p>${block("Suggested comparison", answer.test)}`;
function feedback(a, q, revision) {
	const entry = revision ? d.reviews.changes[a][q] : d.designs[q][a];
	const ratings = revision ? d.reviews.ratings[a][q] : d.design[a][q];
	const pair = Object.values(ratings),
		veto = pair.some((x) => x.flag);
	const flags = [
		["legal", "Feasible"],
		["behavior", "Choice"],
		["test", "Test"],
	];
	const tags = flags
		.map(([key, name]) => {
			const n = pair.reduce((n, r) => n + r[key], 0);
			return badge(name + " " + n + "/2", n === 2 ? "good" : "risk");
		})
		.join("");
	const advice = entries(ratings)
		.map(([reader, mark], i) => {
			const text = revision
				? mark.advice_reason
				: d.reasons?.[a]?.[q]?.[reader]?.advice;
			return block(
				"Reader " + (i + 1) + (revision ? " · rank " + mark.rank : ""),
				text,
			);
		})
		.join("");
	const why = entries(ratings)
		.map(([reader, mark], i) => {
			const text = revision
				? mark.evidence_reason
				: d.reasons?.[a]?.[q]?.[reader]?.evidence;
			return block(
				"Evidence reader " +
					(i + 1) +
					" · " +
					mark.contributions +
					" supported",
				text,
			);
		})
		.join("");
	const n = veto ? 0 : Math.min(...pair.map((m) => m.contributions));
	let content = `<div class="block"><strong>Design assessment</strong>${tags}</div>${advice}`;
	if (revision && a !== "U")
		content += block(
			{
				keep: "Kept",
				change_test: "Changed the test",
				revise: "Changed the edit",
			}[entry.action],
			entry.rationale,
		);
	if (entry.keys.length) {
		content += `<div class="block"><strong>Evidence assessment</strong>${badge(veto ? "At least one concern" : n + " supported contribution" + (n === 1 ? "" : "s"), veto ? "risk" : n > 0 ? "good" : "muted")}</div>`;
		content +=
			entry.keys.map((k, i) => evidence(k, "Account " + (i + 1))).join("") +
			block("Maker’s explanation", entry.link) +
			why;
	} else
		content += small(
			"No accounts cited. Evidence credit requires a traceable reference.",
		);
	if (!revision && d.edits[q]?.arm === a) {
		const changed = d.edits[q];
		content += detail(
			"Inspect the later version",
			small(
				"The first version above was graded before the client finished. This later version kept the same citations and was graded again in the sensitivity study.",
			) +
				plain(changed) +
				block(
					"Later assessment",
					Object.values(d.revised[a][q])
						.map(
							(r, i) =>
								"Reader " +
								(i + 1) +
								" " +
								(r.legal && r.behavior && r.test ? "passed" : "did not pass") +
								" the design",
						)
						.join(". ") + ".",
				),
		);
	}
	return content;
}
const designs = () => (now.round === "initial" ? first : later);
const alternatives = (selected, other) =>
	Object.fromEntries(
		entries(designs())
			.filter(([a]) => a !== other)
			.map(([k, v]) => [k, k === selected ? "Showing " + v : v]),
	);
function design(q) {
	const revision = now.round === "review";
	const names = designs();
	const control = revision ? ["C", "D"] : ["U", "P"];
	// Reverse the initial presentation deterministically across tasks.
	const pair = now.reveal
		? [now.left, now.right]
		: ids(d.designs).indexOf(q) % 2 === 0
			? control
			: control.reverse();
	function show(a, i) {
		const item = revision ? d.reviews.changes[a][q] : d.designs[q][a];
		const title = now.reveal ? names[a] : "Proposal " + (i + 1);
		return column(
			title,
			plain(item) + (now.reveal ? feedback(a, q, revision) : ""),
		);
	}
	const selectors = pair
		.map(
			(a, i) =>
				`<label class="smallcap">${i ? "Right" : "Left"}<select id="${i ? "right" : "left"}">${options(alternatives(a, pair[1 - i]), a)}</select></label>`,
		)
		.join("");
	const heads = now.reveal
		? selectors
		: hint("Which proposal would you implement and test first?");
	const [left, right] = pair.map((a) =>
		revision ? d.reviews.changes[a][q] : d.designs[q][a],
	);
	const note =
		left.proposal === right.proposal
			? notice(
					left.test === right.test
						? "Both suggestions are identical. Reviewers assessed this version once."
						: "Both versions keep the same change to the game. They differ in how they test it.",
				)
			: "";
	const rr = revision ? d.reviews.critique[q] : null;
	const critique =
		rr && now.reveal
			? `<div class="paper">${detail("See the shared critique and search phrases", block("Fixed rule", rr.rule) + block("Expected behavior", rr.prediction) + block("Rival risk", rr.risk) + block("Test", rr.check) + block("Search for the decision", rr.behavior_query) + block("Search for the risk", rr.risk_query) + small("An isolated client supplied these predictions without seeing the reports. The search phrases are queries, never observations."))}</div>`
			: "";
	return (
		question(q, d.tasks.makers[q]) +
		`<div class="sortbar">${heads}<button class="btn" id="reveal">${now.reveal ? "Hide and reset" : "Reveal sources and assessments"}</button></div>` +
		note +
		dual(...pair.map(show)) +
		critique +
		small(
			revision
				? "The four versions include a shared original, an unaided revision and two evidence-assisted revisions. Readers saw identical visible proposals once and could assign ties. Rankings cover all versions, including those outside this view."
				: "The original study graded each version independently. Readers could not see sources in the design assessment. Separate readers considered how each cited account informed the edit.",
		) +
		(now.reveal
			? notice("These are proposed tests. No game sessions were measured here.")
			: "")
	);
}
function filters() {
	if (now.tab === "search")
		return {
			all: "All 96 questions",
			won: "Moved into first",
			lost: "Lost first place",
			kept: "Both first",
			miss: "Neither first",
		};
	if (now.tab === "design")
		return {
			all: "All 36 briefs",
			design: "New designs",
			revision: "Existing ideas",
			edits: "Late revisions",
		};
	if (now.panel === "matched")
		return {
			all: "All 36 questions",
			personal: "One player",
			compare: "Two perspectives",
		};
	return {
		all: "All 72 questions",
		action: "Action",
		reaction: "Reaction",
		synthesis: "Synthesis",
		contrast: "Contrast",
		better: "More useful with eight",
		worse: "Less useful with eight",
	};
}
function questionSet() {
	if (now.tab === "search") return d.tasks.control;
	if (now.tab === "design")
		return Object.fromEntries(
			ids(d.designs).map((q) => [q, d.tasks.makers[q]]),
		);
	if (now.panel === "matched")
		return Object.fromEntries(
			ids(d.matched_keys.P).map((q) => [q, d.tasks.makers[q]]),
		);
	return d.tasks.open;
}
function filtered() {
	const t = questionSet(),
		filter = now.filter;
	return ids(t).filter((q) => {
		if (filter === "all") return true;
		if (now.tab === "search") return status(q, 1) === filter;
		if (filter === "edits") return q in d.edits;
		if (filter === "better" || filter === "worse") {
			const a = votes(publicMarks.A[q]).useful,
				e = votes(publicMarks.E[q]).useful;
			return filter === "better" ? e && !a : a && !e;
		}
		return filter === t[q].kind;
	});
}
function hide() {
	now.reveal = false;
	now.left = now.round === "initial" ? "U" : "C";
	now.right = now.round === "initial" ? "P" : "D";
}
function showCase(q) {
	const t = questionSet();
	const order = filtered();
	if (!order.includes(q)) q = order[0];
	now.q = q;
	const num = order.indexOf(q);
	const tab = now.tab;
	el("caseKind").textContent = {
		search: "01   /   Hidden source",
		open: "02   /   Open prompts",
		design: "03   /   Practical decisions",
	}[tab];
	el("caseTitle").textContent = titles[tab];
	el("position").textContent = num + 1 + " of " + order.length;
	el("prev").disabled = el("next").disabled = order.length < 2;
	el("slice").innerHTML = options(filters(), now.filter);
	el("case").innerHTML = options(
		Object.fromEntries(
			order.map((id) => [id, id.toUpperCase() + " · " + t[id].question]),
		),
		q,
	);
	el("mode").innerHTML =
		tab === "open"
			? seg(panels(), now.panel, "panel", "Answer study")
			: tab === "design" && d.reviews
				? seg(
						{ initial: "First draft", review: "After critique" },
						now.round,
						"round",
						"Design study",
					)
				: "";
	el("caseBody").innerHTML = { search, open: openRows, design }[tab](q);
}
function visit(tab, q = null, viewRound = "initial") {
	now.tab = tab;
	now.filter = "all";
	now.round = viewRound;
	now.panel = "core";
	hide();
	const view = tab === "home" || tab === "method" ? tab : "explorer";
	for (const key of ["home", "method", "explorer"])
		el(key).hidden = key !== view;
	for (const n of el("nav").querySelectorAll("button")) {
		if (n.dataset.tab === tab) n.setAttribute("aria-current", "page");
		else n.removeAttribute("aria-current");
	}
	if (view === "explorer")
		showCase(q || { open: "o05", search: "s12", design: "i19" }[tab]);
	document.title = "FunAtlas · " + titles[tab];
	el("content").focus({ preventScroll: true });
	window.scrollTo(0, 0);
}
document.addEventListener("click", (e) => {
	const b = e.target.closest("button");
	if (!b || b.disabled) return;
	const { tab, cut, case: path, panel, round } = b.dataset;
	if (cut) setCut(+cut);
	if (tab) visit(tab);
	if (path) visit(...path.split("/"));
	if (panel || round) {
		const keep = panel && [now.panel, panel].includes("matched") ? null : now.q;
		if (panel) now.panel = panel;
		if (round) now.round = round;
		now.filter = "all";
		hide();
		showCase(keep);
		el("mode")
			.querySelector("[aria-pressed=true]")
			.focus({ preventScroll: true });
	}
	if (b.id === "prev" || b.id === "next") {
		const item = filtered();
		hide();
		showCase(
			item[
				(item.indexOf(now.q) + (b.id === "prev" ? -1 : 1) + item.length) %
					item.length
			],
		);
	}
	if (b.id === "reveal") {
		if (now.reveal) hide();
		else {
			if (ids(d.designs).indexOf(now.q) % 2)
				[now.left, now.right] = [now.right, now.left];
			now.reveal = true;
		}
		showCase(now.q);
		el("reveal").focus({ preventScroll: true });
	}
});
document.addEventListener("change", (e) => {
	const { id, value } = e.target;
	if (id === "slice") {
		now.filter = value;
		hide();
		showCase(null);
	}
	if (id === "case") {
		hide();
		showCase(value);
	}
	if (id === "left" || id === "right") {
		now[id] = value;
		showCase(now.q);
		el(id).focus({ preventScroll: true });
	}
});

function table(heads, rows) {
	return `<div class="tablewrap"><table><thead><tr>${heads.map((t) => `<th scope="col">${esc(t)}</th>`).join("")}</tr></thead><tbody>${rows.map((row) => `<tr>${row.map((cell) => `<td>${esc(cell)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
}
function summary(key, items, dims, cut = "overall") {
	return table(
		["Workflow", ...Object.values(dims)],
		entries(items).map(([a, name]) => [
			name,
			...Object.keys(dims).map((v) => s[key][cut].counts[a][v]),
		]),
	);
}
const tally = {
	complete: "Complete",
	useful: "Useful incl. complete",
	flag: "Flagged",
};
const ranks = { top1: "First", top3: "Top 3", top8: "Top 8" };
const base = { A: "Original eight", E: "Expanded eight" };
const variants = {
	A: "Original",
	B: "Local list",
	K: "Single selection",
	L: "Planned search",
};
const paths = {
	A: "Original + response",
	S: "Semantic + response",
	L: "Planned + response",
};
const after = {
	A: "Original + response",
	L: "Planned + response",
	N: "Planned citation alone",
	K: "Single selection alone",
};
const reviewDims = {
	legal: "Feasible",
	behavior: "Choice",
	test: "Test",
	advice: "All three",
	flag: "Flag",
	grounded: "All + two accounts",
};
const study = (name, title, content) =>
	`<article class="card"><p class="kicker">${name}</p><h2>${title}</h2>${content}</article>`;
const p = (t) => `<p>${t}</p>`;
const singleStudy = () =>
	summary("control", variants, ranks) +
	small(
		"The first three and eight are inclusive. The local list holds up to 32. The selector can move up to six records forward and keeps other candidates in order.",
	);
const lower = () =>
	summary("target_answer", paths, {
		input: "Visible",
		citation: "Cited",
		...tally,
	});
const tiny = (v) => Number(v.toPrecision(3)).toString();
function matched() {
	if (!s.matched_public) return "";
	const rows = [];
	for (const [set, codes] of [
		["matched_public", { P: "Panel", Q: "Panel + perspectives" }],
		[
			"matched_private",
			{ R: "Archive · question", H: "Archive · two languages" },
		],
	]) {
		for (const [a, name] of entries(codes)) {
			const m = s[set],
				n = m.overall.counts[a];
			rows.push([
				name,
				n.complete,
				n.useful,
				n.flag,
				m["kind-personal"].counts[a].complete,
				m["kind-compare"].counts[a].complete,
			]);
		}
	}
	const pairs = ["matched_public", "matched_private"].map(
		(k) => Object.values(s[k].overall.paired)[0].complete,
	);
	const v = [...pairs].sort((a, b) => a.p - b.p);
	const adjusted = (r) => tiny(Math.min(1, Math.max(2 * v[0].p, r.p)));
	const text = pairs
		.map(
			(r, i) =>
				`${i ? "Archive" : "Public library"} gained ${r.wins.length} and lost ${r.losses.length} complete answers (adjusted p = ${adjusted(r)}).`,
		)
		.join(" ");
	return (
		table(
			[
				"36 new questions",
				"Complete",
				"Useful",
				"Flags",
				"One / 18",
				"Two / 18",
			],
			rows,
		) + small(text)
	);
}
function reviewTable() {
	if (!s.challenge) return "";
	const r = s.challenge;
	const answers = ["CD", "AD", "UC", "UA", "UD", "CA"]
		.map((key) => [key, r.preference[key]])
		.map(([key, m]) => [
			later[key[1]] + " vs " + later[key[0]],
			m.wins.length,
			m.losses.length,
			m.tie.length,
			m.mixed.length + m.conflict.length,
			tiny(r.decision.adjusted[key] ?? m.p),
		]);
	return (
		table(
			["Preference over 36", "Wins", "Losses", "Tied", "Disagree", "p"],
			answers,
		) +
		small(
			"Both readers must prefer the same option. Tied means both gave equal rank. Disagree includes single-reader ties. The first two rows use Holm adjustment. Other rows are exploratory.",
		)
	);
}
function extras() {
	if (!s.challenge) return "";
	const r = s.challenge,
		b = r.preference.CD,
		c = r.preference.AD;
	const gained = b.wins.length,
		lost = b.losses.length;
	return study(
		"04 &nbsp; / &nbsp; Revisiting all 36 proposals",
		"Does the evidence change the decision?",
		p(
			"Make a proposal before seeing any examples. An independent critic identifies an assumption and an alternative. Each editor receives the same proposal and critique, along with zero or eight reports. Two readers rank the edits with the source labels hidden.",
		) +
			`<div class="thirds">${tile("Directed vs critique alone", gained + " wins", lost + " losses · " + (36 - gained - lost) + " unresolved")}${tile("Directed vs old search", c.wins.length + " wins", c.losses.length + " losses · " + (36 - c.wins.length - c.losses.length) + " unresolved")}${tile("Directed revisions", r.decisions.D.revise || 0, "Gameplay proposals changed")}</div>` +
			p(
				r.decision.passes
					? "Both strict contrasts passed in this repeated set. Fresh problems and playable tests still matter."
					: "Directed evidence did not pass both practical comparisons. The initial proposals were already strong under this rubric.",
			) +
			qlink("design/a03/review", "Inspect an edit after critique"),
	);
}
function methods() {
	const money = d.usage.total;
	return (
		study(
			"Scope",
			"What the engine could see",
			`<div class="thirds">${tile("Existing catalog", "7,300", "Six game categories")}${tile("Titles with a record", "5,155", "Including store leads")}${tile("Player reports", "16,570", "16,365 reviews and 205 discussion records")}</div>` +
				p(
					"The frozen release holds 19,397 notes and 717 store leads. Only player channels qualify in the consultation tests. A note represents one experience. A different document does not establish a different person. Source labels can be wrong.",
				) +
				p(
					"Each case is one question, regardless of how many documents or graders it has. The 96 source-derived controls, 72 independent open requests and 72 further maker requests use separate denominators. The last group divides into 36 experience questions and 36 design briefs. Follow-up assessments reuse the same tasks.",
				) +
				p(
					"Writers and readers were separate AI contexts in one model family. No human play or enjoyment was measured. We held the question, genre and instructions constant within comparisons. The study records where reading budgets or the number of passes changed.",
				) +
				detail(
					"Frozen release and protocol identifiers",
					Object.entries({ edition: d.edition, ...d.locks })
						.map(
							([k, v]) =>
								`<div class="block"><strong>${esc(k)}</strong><code>${esc(v)}</code></div>`,
						)
						.join(""),
				),
		) +
		study(
			"01 &nbsp; / &nbsp; 96 assigned accounts",
			"Retrieval and reading are separate outcomes",
			p(
				"Four writers each turned 24 held-out accounts into questions. They omitted game names and paraphrased the experience. The engine received the question and genre. A reader may accept a different source if it actually supports the answer.",
			) +
				singleStudy() +
				p(
					"The old search combines contextual vectors and text with term anchors. The candidate list rotates that contextual view with a statement embedding and BM25. One Flash request reads the local shortlist. The planned alternative classifies intent, generates probes and selects evidence. Each gate keeps source boundaries and scope.",
				) +
				p(
					"The prespecified trial measured citation of the hidden account by a full response. The planned path gained eight and lost one. The net gain of seven missed the required ten. Unsupported claims rose, and the number of useful answers stayed flat.",
				) +
				lower() +
				p(
					"We then removed the free-form caveat in a separate masked assessment. A source on its own often worked for a narrow lookup, with 88 complete responses under single selection and 77 for the original writer. On 36 open personal questions, showing only the planned citation reduced usefulness from nine to three.",
				) +
				summary("control_caveats", after, tally) +
				detail(
					"Earlier 48 development questions",
					summary("earlier", variants, ranks) +
						small(
							"Includes the first 12 questions tried with the one-call option. These do not add to the 96.",
						),
				),
		) +
		study(
			"02 &nbsp; / &nbsp; 72 open questions",
			"The maker may ask about something the library lacks",
			p(
				"Authors without database access supplied a question and a private criterion. Each of three authors wrote one of each kind in six genres. Only the reviewers saw the criterion. Expanded search can plan and seek an additional observation to address a gap.",
			) +
				summary("maker", base, tally) +
				p(
					"The extra three complete answers all concerned a single player. The combined tasks stayed at three of 36 complete. The pooled useful gain (11 wins, one loss) is exploratory. None of the prespecified complete-answer improvements passed.",
				) +
				detail(
					"Breakdown by request",
					table(
						[
							"18 each",
							"Old complete",
							"New complete",
							"Old useful",
							"New useful",
						],
						["action", "reaction", "synthesis", "contrast"].map((kind) => {
							const m = s.maker["kind-" + kind].counts;
							return [
								cap(kind),
								m.A.complete,
								m.E.complete,
								m.A.useful,
								m.E.useful,
							];
						}),
					),
				) +
				detail(
					"Using Flash as the writer",
					summary(
						"flash",
						{
							A: "Original",
							S: "Semantic search",
							B: "Local mix",
							C: "Rewrites",
							D: "Topic pages",
							E: "Expanded",
							L: "Planned",
						},
						tally,
					) + small("Same population, different writers. Count every failure."),
				) +
				(s.panel
					? detail(
							"Regrading with 32 public candidates",
							summary("panel", { ...base, P: "Larger panel" }, tally) +
								small(
									"Exploratory. We retained the original title failure on E24. In the repaired serving build the request succeeds.",
								),
						)
					: ""),
		) +
		study(
			"Source boundary",
			"How much was recoverable?",
			p(
				"An older diagnosis graded 1,154 question–record pairs for 42 prompts. Thirty prompts had no direct evidence among examined candidates. Searching stored captures recovered something related for 29 of those 30 and a direct match for three. This targeted sample cannot estimate the general rejection rate.",
			) +
				p(
					"An exploratory comparison over 18 contrasting experiences changed language, query, document context and reading budget. Two readers found directly contrasting examples in 2 vs 10 selections. Fully supported answers went from 0 to 5. A reaction to rankings in general, for example, need not involve a global leaderboard.",
				) +
				(s.matched_public
					? p(
							"In the next study each arm could display 32 observations per request. The public comparison changed the two search perspectives. The internal comparison combined term intersections with a second language. The two corpora stay separate. Neighbouring passages require verification against the original bytes.",
						) +
						matched() +
						small(
							"The operator-only material is neither redistributed nor accessible through this reader. Its scores do not estimate performance of the public release.",
						)
					: ""),
		) +
		study(
			"03 &nbsp; / &nbsp; 36 designs",
			"Did the proposed change improve?",
			p(
				"One model family acted as game makers. We varied the evidence and kept question, constraints and response length fixed. Reports were optional. Two readers graded the proposals alone. Two others checked contributions and unsupported claims. The last column requires agreement on all design checks and two distinct contributions without a flag.",
			) +
				summary("design", first, reviewDims) +
				p(
					"The larger panel beat the original on four grounded designs and lost two. One client finished seven edits after initial collection. Four fresh readers checked the later version. The result remained inconclusive.",
				) +
				detail("Later version", summary("revised", first, reviewDims)),
		) +
		(s.challenge
			? study(
					"04 &nbsp; / &nbsp; Repeat with a critique",
					"Does revision benefit from evidence?",
					reviewTable() +
						summary("challenge", later, reviewDims) +
						p(
							"A proposal can stay intact. The original draft receives no extra editing pass. Compare directed evidence with critique alone and with the archived eight. The two searches returned 288 reports each, with 12 shared reports when compared within each question.",
						),
				)
			: "") +
		study(
			"Controls",
			"What would count as a useful improvement?",
			p(
				"Complete means both readers accepted every material condition. Useful also includes a partial answer that correctly identifies the gap. Either flag overrides credit. No response counts as a miss. One account must support one episode. A proposed explanation may connect separate observations when it is clearly tentative.",
			) +
				p(
					"For 36-task primary comparisons we required six net additional complete answers, no loss in usefulness, no additional flags and a paired two-sided exact sign p below .05 with the applicable Holm correction. The absolute goals were at least 18 complete, 27 useful and at most one flag. The critique study instead measures practical preference, checking feasibility and flags. Shared writers, repeated questions and model judgments limit generalization.",
				) +
				p(
					"A change in a written test plan does not establish a change in behavior. Validate legal actions and timing in a playable build, then use comparable human sessions to assess the intended experience.",
				),
		) +
		study(
			"Operations",
			"What ran locally and what was metered",
			p(
				"PostgreSQL with pgvector, a frozen E5 embedding index and an SQLite text index support local lookup. The panel can run in an isolated MCP process without provider credentials. DeepSeek Flash selection is a separate, explicit operation.",
			) +
				`<div class="thirds">${tile("Hosted requests", money.calls.toLocaleString("en-US"), "All stages in the study")}${tile("Receipt estimate", "¥" + (money.amount / 1e8).toFixed(2), "Across all metered stages")}${tile("96 selections", "¥" + (s.control.costs.one / 1e8).toFixed(3), "Three calls per question cost ¥" + (s.control.costs.three / 1e8).toFixed(3))}</div>` +
				p(
					"This uses conservative token rates, including cache hits. It is not a provider invoice. It excludes agent subscriptions, infrastructure and past data preparation. The offline bundle contains a standard-library verifier and individual receipts stripped of inputs.",
				) +
				detail(
					"Related work",
					`<ul><li>WiCER (2026) examines facts lost while compiling a knowledge base.</li><li>S2G-RAG (ACL 2026) uses evidence sufficiency to guide follow-up retrieval.</li><li>Recall Is Not Completeness (NLLP 2026) separates retrieving individual observations from finding the necessary set.</li><li>CoBG (2026) studies review-grounded rulebook critique. Return or Revise? (2026) separates revision gains from harms.</li></ul>` +
						small(
							"Sources and research notes are in the accompanying audit bundle.",
						),
				),
		)
	);
}

function printReport() {
	const pages = [];
	const sheet = (topic, headline, body) => {
		const n = String(pages.length + 1).padStart(2, "0");
		pages.push(
			`<article class="sheet"><header><img alt="FunAtlas" src="${document.querySelector(".brand img").src}"><span class="smallcap">Research &nbsp; / &nbsp; 17 December 2026</span></header><div class="sheetmain"><p class="kicker">${n} &nbsp; / &nbsp; ${topic}</p><h1>${headline}</h1>${body}</div><footer>FunAtlas &nbsp; · &nbsp; Engine study<span>${n}</span></footer></article>`,
		);
	};
	const h = (t) => `<h2>${t}</h2>`;
	const m = map(1);
	sheet(
		"Decision",
		"Where does player evidence help a game maker?",
		p(
			"An optional selection step made it easier to locate a particular experience. We have much weaker evidence for making a better design decision. Preserve the sources and make the limits visible.",
		) +
			h("Finding one assigned report") +
			`<div class="ranks">${m.grid}</div><div class="legend">${m.legend}</div>` +
			small(
				"We tested 96 questions with known sources. Four authors wrote them from held-out accounts. Neither the searcher nor the writer received those targets. One extra selection call gained 14 first hits and lost two against the original search.",
			) +
			h("Questions without known answers") +
			summary("maker", base, tally) +
			small(
				"Three authors wrote 72 questions without consulting the corpus. The additional useful answers justify investigation. Complete answers remain uncommon.",
			) +
			h("Practical decision") +
			p(
				"Offer an inspectable local panel. Use one optional Flash call for a specific report. Keep automatic advice experimental. A single interesting example cannot establish that a rule caused an experience.",
			) +
			notice(
				"Two masked AI readings were required. These results measure evidence and written proposals. No human preferences, play or enjoyment were tested.",
			),
	);
	sheet(
		"Known accounts",
		"A better rank does not guarantee a better answer",
		singleStudy() +
			h("Following the original writer through the pipeline") +
			lower() +
			p(
				"The primary test specified ten additional exact citations. We observed seven, with eight gains and one loss (p = .039). Unsupported claims rose. The full system failed that gate.",
			) +
			h("A separate read without the generated caveat") +
			summary("control_caveats", after, tally) +
			p(
				"The one-call operation presents a source directly. Under a new assessment it gained 11 complete answers with no losses compared with the original writer. This is a follow-up on known tasks. A near match can require an explanation on open requests.",
			) +
			small(
				"First position under single selection was 89/96 versus 77/96. The paired p value is .0042 before adjustment for exploratory comparisons. The earlier 48 development cases are excluded.",
			),
	);
	function example(q) {
		const r = ctrl[q];
		return (
			h(q.toUpperCase() + "   /   " + d.tasks.control[q].question) +
			p(
				"The original rank was " +
					rank(q, "A") +
					". The local rank was " +
					rank(q, "B") +
					". With one Flash call the intended report was " +
					rank(q, "K") +
					".",
			) +
			evidence(r.target, "Assigned source", true) +
			(r.K[0] !== r.target
				? evidence(r.K[0], "Selected ahead of the target")
				: "")
		);
	}
	sheet(
		"Case audit",
		"Follow a recovery and a regression",
		example("s12") +
			example("n17") +
			small(
				"Statements are released descriptions of individual player experiences. They do not establish how common the experience was. Open the HTML companion to inspect the candidates, source digests and reviewer decisions.",
			),
	);
	sheet(
		"Open questions",
		"Require the whole event",
		p(
			"Two reviewers had to accept all material conditions. A partial answer can count as useful only if it identifies a genuine part of the experience and accurately bounds the gap.",
		) +
			table(
				["Public search with eight", "Complete", "Useful", "Flags"],
				["personal", "combined"].flatMap((k, i) =>
					["A", "E"].map((a) => {
						const v = s.maker[k].counts[a];
						return [
							(i ? "Two sources" : "One source") + " · " + base[a],
							v.complete,
							v.useful,
							v.flag,
						];
					}),
				),
			) +
			h("What else was tried") +
			p(
				"In an older experiment 42 questions produced 1,154 assessed pairs. Of 30 prompts lacking a direct hit, an archive search recovered related material for 29 and a direct example for only three. These are selected failures. A low rate here cannot estimate the number of good reviews discarded by a filter.",
			) +
			p(
				"On 18 contrast prompts, changing language, query, context and reading budget together improved verified differences from 2 to 10, and complete answers from 0 to 5. A generic ranking complaint still cannot answer a question about a worldwide leaderboard.",
			) +
			(s.matched_public
				? h("New questions with the same 32-report limit") +
					matched() +
					small(
						"P and Q use released reports. H and R use a private, broader archive. Only within-corpus contrasts are interpretable.",
					)
				: h("Reading a partial answer") +
					p(
						"Removing the generated caveat reduced useful planned answers from nine to three on the 36 personal questions. Do not generalize the narrower success on assigned reports.",
					)),
	);
	sheet(
		"Written proposals",
		"Which change would you build?",
		p(
			"Each maker sees the same brief, constraint and word limit. Two masked readers grade the proposed change and test. Two others see the sources to assess what each observation contributes.",
		) +
			summary("design", first, reviewDims) +
			small(
				"All + two accounts requires feasible advice, a voluntary action, a discriminating test, two distinct contributions and no flag. The larger panel gained four and lost two against the old search on this endpoint.",
			) +
			p(
				"Seven proposals changed after the first import. Their citations stayed fixed. Rechecking the later versions with new readers left the conclusion unchanged.",
			) +
			h("A second pass on each original draft") +
			(s.challenge
				? reviewTable() +
					p(
						s.challenge.decision.passes
							? "The strict preference rule passed in this repeated set. Test again on fresh briefs."
							: "The directed search failed the combined preference rule. Do not select an architecture on that result.",
					)
				: p(
						"The same initial drafts, critique and word budget can isolate how useful the evidence is compared with an equally resourced second pass.",
					)),
	);
	sheet(
		"Reproduction",
		"What the measurements cover",
		h("Which library was searched?") +
			p(
				"Of 7,300 catalog titles, 5,155 have searchable material. The release has 19,397 notes plus 717 store leads. The public evidence search sees only 16,365 player reviews and 205 discussion records. No new source collection was needed.",
			) +
			h("Which operations cost money?") +
			p(
				"PostgreSQL, the statement matrix and full-text retrieval run locally. An optional selection call examines up to 32 reports. For 96 lookups, measured token usage implies ¥0.218 for the one-call operation against ¥0.412 for the three earlier stages, excluding the writer.",
			) +
			p(
				"Across 3,262 hosted requests the study estimated ¥4.40 using conservative input, cache and output rates. This does not include subscriptions, servers or earlier work. The provider invoice may differ.",
			) +
			h("How to verify") +
			p(
				"The HTML report contains the public cases. The audit archive provides question-level measurements, masked votes, stage receipts, method notes and the negative results. Run python -I audit.py from the extracted directory to verify file hashes and recompute the tables.",
			) +
			h("Limits") +
			p(
				"The agents and readers are separate contexts in one model family. They may share errors. The 36-case primary tests required six net gains, a paired exact sign test, usefulness and factual safeguards. Secondary results on reused prompts remain exploratory. No test here establishes that a player had more fun.",
			) +
			small(
				"Sources, full protocols and article links are in the audit bundle. The archive contains no unapproved player text or personal credentials.",
			),
	);
	el("printout").innerHTML = pages.join("");
}
setCut(1);
el("protocol").innerHTML = methods();
el("laterHome").innerHTML = extras();
printReport();
visit("home");
