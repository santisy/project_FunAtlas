"use strict";
const {
	results: r,
	cases,
	designs,
	supply,
	reranked,
} = JSON.parse(document.getElementById("dataset").textContent);
const $ = (id) => document.getElementById(id);
const names = {
	v04: "Earlier v0.4",
	v05: "Released v0.5",
	other: "Other questions",
	same: "Same questions",
};
const options = {
	empty: "No examples",
	offered: "With examples",
	controlled: "Rules first",
};
const numbers = Object.keys(cases);
const direct = (note) => note.first === "direct" && note.second === "direct";
const has = (ed, q, mode = "checked") =>
	r.comparison.editions[ed][mode].cases[q].direct;
function node(tag, cls, text) {
	const el = document.createElement(tag);
	if (cls) el.className = cls;
	if (text !== undefined) el.textContent = text;
	return el;
}
function row(target, cells, header = false) {
	const tr = node("tr");
	for (const value of cells) tr.append(node(header ? "th" : "td", "", value));
	target.append(tr);
}
function pill(label, status = false, warn = false) {
	return node(
		"span",
		"pill" + (status ? " good" : warn ? " amber" : ""),
		label,
	);
}
function tile(parent, label, cls, key, description, handler) {
	const btn = node("button", cls, label);
	btn.dataset.key = key;
	btn.title = description;
	btn.setAttribute("aria-label", label + " · " + description);
	btn.addEventListener("click", () => handler(key));
	parent.append(btn);
}
function highlight(target, key) {
	for (const t of target.querySelectorAll("[data-key]"))
		t.setAttribute("aria-pressed", String(t.dataset.key === key));
}
function switcher(parent, keys, key, handler) {
	const btns = node("div", "btns");
	for (const [delta, symbol] of [
		[-1, "←"],
		[1, "→"],
	]) {
		const b = node("button", "", symbol);
		b.title = delta < 0 ? "Previous task" : "Next task";
		b.setAttribute("aria-label", b.title);
		b.addEventListener("click", () =>
			handler(keys[(keys.indexOf(key) + delta + keys.length) % keys.length]),
		);
		btns.append(b);
	}
	parent.append(btns);
}
for (const control of document.querySelectorAll("nav button")) {
	control.addEventListener("click", () => {
		for (const p of document.querySelectorAll("main section"))
			p.hidden = p.id !== control.dataset.panel;
		for (const t of document.querySelectorAll("nav button"))
			t.setAttribute("aria-pressed", String(t === control));
	});
}
for (const metric of ["standard", "checked", "selected"]) {
	const label = {
		standard: "Direct record in the initial 10",
		checked: "Direct record in up to 24",
		selected: "Maker selected a direct record",
	}[metric];
	$("chart").append(node("div", "rowlabel", label));
	for (const ed of ["v04", "v05"]) {
		const flags = numbers.map((q) =>
			metric === "selected"
				? r.selection.editions[ed].cases[q].direct
				: has(ed, q, metric),
		);
		const caption = node("div", "value", ed === "v04" ? "v0.4" : "v0.5");
		caption.append(node("strong", "", flags.filter(Boolean).length + " / 30"));
		const line = node("div", "line");
		flags.forEach((hit, i) => {
			const marker = node("i", hit ? "hit" : "");
			if (
				hit &&
				ed === "v04" &&
				!has("v05", numbers[i], metric === "standard" ? "standard" : "checked")
			)
				marker.className = "exception";
			marker.title =
				numbers[i].toUpperCase() +
				" · " +
				(hit ? "Direct match" : "No confirmed match");
			line.append(marker);
		});
		$("chart").append(caption, line);
	}
}
$("chart").append(
	node("p", "", "Each cell is one question. Orange marks a lost match."),
);
const genres = {
	deckbuilder: "Deckbuilder",
	management: "Management",
	puzzle: "Puzzle",
	idle: "Idle",
	arcade: "Arcade",
	tabletop: "Tabletop",
};
for (const name of new Set(numbers.map((q) => cases[q].genre))) {
	const group = node("div", "group");
	group.append(node("b", "", genres[name]));
	for (const q of numbers.filter((t) => cases[t].genre === name)) {
		const cls = has("v05", q) ? "hot" : has("v04", q) ? "lost" : "soft";
		tile(group, q.slice(1), cls, q, cases[q].question, selectQuestion);
	}
	$("grid").append(group);
}
let current = "h07";
function selectQuestion(q) {
	current = q;
	const c = cases[q];
	highlight($("grid"), q);
	const header = node("div", "row");
	header.append(
		node(
			"div",
			"label",
			genres[c.genre] + "  /  " + q.toUpperCase() + "  /  " + c.scope,
		),
	);
	switcher(header, numbers, q, selectQuestion);
	$("question").replaceChildren(
		header,
		node("div", "topic", c.question),
		node("p", "quiet", "Scoring criterion · " + c.criterion),
	);
	$("picks").replaceChildren();
	for (const ed of ["v04", "v05"]) {
		const pick = r.selection.editions[ed].cases[q];
		const block = node("div", "pick");
		const caption = node("div", "cap");
		const result = pick.direct
			? "Confirmed direct"
			: pick.unconfirmed
				? "Disputed direct"
				: pick.abstain
					? "No selection"
					: "Partial or weaker";
		caption.append(
			node("span", "label", names[ed]),
			pill(result, pick.direct, pick.unconfirmed),
		);
		block.append(caption);
		if (pick.slot) {
			const info = c.records[c.lists[ed].checked[pick.slot - 1]];
			block.append(
				node("h3", "", info.game),
				node("p", "statement", info.statement),
				node("small", "", info.limit),
				node(
					"p",
					"quiet",
					"Rank " +
						pick.slot +
						" of " +
						c.lists[ed].checked.length +
						" · Maker chose " +
						pick.fit +
						" · Readers " +
						info.first +
						" / " +
						(info.second || "unread"),
				),
			);
			const more = node("details");
			more.append(
				node("summary", "", "Record key"),
				node("p", "keys", info.key),
			);
			block.append(more);
		} else {
			block.append(node("p", "", "The maker passed on this list."));
		}
		$("picks").append(block);
	}
	const repeat = r.revisit.cases[q];
	$("revisit").replaceChildren();
	if (repeat.returned) {
		const game = Object.values(c.records).find(
			(x) => x.key === repeat.returned,
		).game;
		const text =
			"Same-project revisit · Restoring the prior pick from " +
			game +
			" in the last slot " +
			(repeat.after.direct && !repeat.before.direct
				? "brings back a direct record."
				: "does not add a direct record.") +
			" This check uses the earlier choice. It cannot help a first-time maker.";
		$("revisit").append(node("div", "note warn", text));
	}
	if (has("v05", q) && !r.selection.editions.v05.cases[q].direct) {
		const rank = c.lists.v05.checked.findIndex((key) => direct(c.records[key]));
		const missed = c.records[c.lists.v05.checked[rank]];
		$("revisit").append(
			node(
				"div",
				"note warn",
				"Missed by the maker · Both readers accepted " +
					missed.game +
					" at rank " +
					(rank + 1) +
					". " +
					missed.statement,
			),
		);
	}
	const audit = supply.cases[q];
	if (audit.status === "outside" || audit.status === "supplement") {
		const group = node("div", "note");
		const isPublic = audit.status === "outside";
		group.append(
			node(
				"b",
				"",
				isPublic
					? "Found in v0.5, outside this list"
					: "An earlier research supplement has a direct account",
			),
		);
		for (const item of audit.records.filter((v) => v.released === isPublic)) {
			const place = item.fused
				? "Rank " + item.fused + " before the list cutoff"
				: isPublic
					? "Absent from both retrieval paths"
					: "Research only";
			group.append(
				node("p", "", item.game + " · " + place + ". " + item.statement),
			);
		}
		group.append(
			node(
				"p",
				"",
				"Both earlier readers agreed on the same observation. The maker did not see it in the released list.",
			),
		);
		$("revisit").append(group);
	} else if (audit.status === "unresolved") {
		$("revisit").append(
			node(
				"div",
				"note",
				"Unresolved · The archived readings do not establish whether a direct account exists elsewhere in this library.",
			),
		);
	}
	if ($("list-details").open) drawLists();
}
function drawLists() {
	const c = cases[current],
		mode = $("mode").value;
	$("lists").replaceChildren();
	for (const ed of ["v04", $("other").value]) {
		const records = c.lists[ed][mode].map((t) => c.records[t]);
		const column = node("div", "pick");
		column.append(
			node("h3", "", names[ed]),
			node(
				"p",
				"quiet",
				records.filter(direct).length + " direct of " + records.length,
			),
		);
		records.forEach((x, i) => {
			const entry = node("div", "history");
			entry.append(
				node("h4", "", i + 1 + ". " + x.game),
				node("p", "", x.statement),
				pill(x.first + " / " + (x.second || "unread"), direct(x)),
			);
			if (x.new) entry.append(document.createTextNode(" "), pill("Added"));
			const more = node("details");
			more.append(
				node("summary", "", "Scope and key"),
				node("small", "", x.limit),
				node("p", "keys", x.key),
			);
			entry.append(more);
			column.append(entry);
		});
		$("lists").append(column);
	}
}
$("list-details").addEventListener("toggle", () => {
	if ($("list-details").open) drawLists();
});
for (const k of ["mode", "other"]) $(k).addEventListener("change", drawLists);
selectQuestion(current);
for (const [key, label] of [
	["outside", "Published, absent from the shortlist"],
	["supplement", "Confirmed only in a research supplement"],
	["unresolved", "No conclusion from these readings"],
]) {
	const matching = numbers.filter((q) => supply.cases[q].status === key);
	row($("missing"), [
		label,
		matching.length,
		matching.slice(0, 3).join(", ").toUpperCase(),
	]);
}
for (const [key, label] of [
	["current", "Released order"],
	["interleaved", "Alternate both rankings"],
	["roles", "Interaction, situation and response"],
]) {
	const d = reranked[key];
	row($("cold"), [
		label,
		d.seen + "/30",
		d.positions,
		d.ungraded,
		d.characters.toLocaleString("en-US"),
	]);
}
for (const ed of ["v04", "v05", "other", "same"]) {
	const a = r.comparison.editions[ed],
		delta = r.comparison.effects.checked[ed];
	const title = {
		v04: "Parent with two prior updates",
		v05: "Release · 2,517 reviews",
		other: "Other questions · 31 notes",
		same: "These questions · 51 notes",
	}[ed];
	row($("editions"), [
		title,
		a.standard.counts.direct + "/30",
		a.checked.counts.direct + "/30",
		delta ? delta.gains.length + " / " + delta.losses.length : "Reference",
	]);
}
const format = (n) => n.toLocaleString("en-US");
for (const name of ["linked-cue", "person"]) {
	const d = r.losses.strata[name];
	row($("strata"), [
		name === "person" ? "No connective cue" : "Explicit connective cue",
		format(d.passages),
		d.approved,
		d.full,
		d.response,
	]);
}
const table = node("table");
row(
	table,
	["Range", "Response", "Progress", "Technical", "Context", "Unclear", "Split"],
	true,
);
for (const v of ["coverage", "depth"]) {
	const a = r.losses.ranges[v].responses;
	row(table, [
		v === "coverage" ? "First" : "Second",
		a.both.response,
		a.both.progress,
		a.both.technical,
		a.both.context,
		a.both.unclear,
		a.split,
	]);
}
$("split").append(table);
for (const name of ["empty", "offered", "controlled"]) {
	const entries = Object.values(r.original_design.a[name]);
	row($("legal"), [
		options[name],
		entries.filter((v) => v.legal).length + "/18",
		entries.filter((v) => v.passed).length + "/18",
		"—",
	]);
}
for (const side of ["a", "b"]) {
	const z = r.design[side].a.counts;
	row($("legal"), [
		"Maker " + side.toUpperCase() + " · three drafts",
		z.legal + "/18",
		z.passed + "/18",
		18 - z.ready,
	]);
}
const designIds = Object.keys(designs);
for (const q of designIds)
	tile(
		$("numbers"),
		q.slice(1),
		r.design.a.a.cases[q].ready ? "hot" : "soft",
		q,
		designs[q].request.question,
		selectDesign,
	);
function selectDesign(q) {
	const card = designs[q],
		req = card.request;
	highlight($("numbers"), q);
	const h = node("div", "row");
	h.append(node("div", "label", q.toUpperCase() + " / " + genres[req.genre]));
	switcher(h, designIds, q, selectDesign);
	$("brief").replaceChildren(
		h,
		node("p", "Ink", req.brief),
		node("p", "Ink", req.question),
		node("p", "quiet", "Scoring criterion · " + card.criterion),
	);
	$("drafts").replaceChildren();
	for (const name of ["empty", "offered", "controlled"]) {
		const grade = r.original_design.a[name][q];
		const section = node("div", "pick"),
			caption = node("div", "cap");
		caption.append(node("h3", "", options[name]));
		let passed = [];
		for (const side of ["a", "b"]) {
			const v = r.design[side].a.cases[q];
			if (v.choice === name && v.ready) passed.push(side.toUpperCase());
		}
		caption.append(
			pill(
				passed.length
					? "Accepted by " + passed.join(" + ")
					: "Withheld or not chosen",
				passed.length > 0,
			),
		);
		section.append(caption);
		const draft = card.answers[name];
		if (draft) {
			section.append(node("p", "", draft.answer));
			const more = node("details");
			more.append(node("summary", "", "Change, measure and reversal"));
			for (const [k, label] of [
				["change", "Change"],
				["observe", "Measure"],
				["reconsider", "Reversal"],
			])
				more.append(node("h4", "", label), node("p", "", draft.experiment[k]));
			section.append(more);
		} else section.append(node("p", "", "No proposal was available."));
		const misses = Object.entries({
			legal: "legality",
			single: "one change",
			decision: "rival predictions",
			metric: "measurement",
		})
			.filter(([k]) => !grade[k])
			.map(([, v]) => v);
		section.append(
			node(
				"div",
				"note" + (misses.length ? " warn" : ""),
				misses.length
					? "Failed checks · " + misses.join(", ")
					: "Passed all four checks",
			),
		);
		$("drafts").append(section);
	}
}
selectDesign(designIds[0]);
