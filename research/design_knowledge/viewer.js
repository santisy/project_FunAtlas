"use strict";
const book = JSON.parse(document.querySelector("#book").textContent);
const main = document.querySelector("#panel"),
	cases = book.decision_examples,
	delta = book.source_comparison;
const x = (v) =>
	String(v).replace(
		/[&<>"']/g,
		(c) =>
			({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
				c
			],
	);
let view = "delta",
	example = 1,
	change = delta.findIndex((s) => s.title === "Wyldernook"),
	reading = "changes",
	row = 0;
const hidden = new Set();
const labels = {
	paired_fields: "Review with both fields",
	remaining_reviews: "Other review",
	discussion: "Discussion",
	wiki: "Wikipedia",
	announcement: "Announcement",
};
const notes = {
	M: "Conditional mechanism",
	R: "Apparent rationale",
	A: "Situated player action",
	O: "Other",
};
const verdict = {
	kept: "Reason retained",
	omitted: "Reason omitted",
	partial: "Partial retention",
	na: "Additional detail",
};
function box(name, value, warn = false) {
	return (
		'<div class="callout ' +
		(warn ? "bound" : "") +
		'"><div class="eyebrow">' +
		x(name) +
		"</div><p>" +
		x(value) +
		"</p></div>"
	);
}
function info(s) {
	const a = s.addition,
		k = a?.anchor;
	const link = s.url
		? '<p><a href="' +
			x(s.url) +
			'" target="_blank" rel="noopener noreferrer">Open source ↗</a></p>'
		: "<p>Check this key in the frozen snapshot. No player identity is published.</p>";
	return (
		"<details><summary>Source and limits</summary><p>" +
		x(s.limit) +
		"</p>" +
		link +
		"<p>" +
		x(s.scope) +
		"</p><code>" +
		x(s.locator) +
		"</code>" +
		(s.attribution ? "<p>" + x(s.attribution) + "</p>" : "") +
		(k
			? "<p>Context bytes " +
				k.start +
				"–" +
				k.end +
				" (end excluded)</p><code>" +
				x(k.sha256) +
				"</code>"
			: "") +
		"</details>"
	);
}
function choices(list, selected, what) {
	return (
		'<select data-field="' +
		what +
		'" aria-label="Select ' +
		what +
		'">' +
		list
			.map(
				(s, i) =>
					'<option value="' +
					i +
					'" ' +
					(i === selected ? "selected" : "") +
					">" +
					x(s) +
					"</option>",
			)
			.join("") +
		"</select>"
	);
}
function comparisons() {
	const total = (grade) =>
		book.changes.filter((r) => r.retention === grade).length;
	const s = delta[change],
		a = s.addition,
		record = book.changes.find((z) => z.id === s.id);
	const title =
		a.role === "rationale"
			? "Design rationale"
			: a.role === "condition"
				? "Missing condition"
				: "Previous price";
	return (
		'<div class="stack"><div class="stats">' +
		[
			[book.changes.length, "Notes checked"],
			[
				book.changes.filter((r) => r.retention !== "na").length,
				"Clear reasons",
			],
			[total("kept"), "Fully retained"],
			[total("partial"), "Partly retained"],
			[total("omitted"), "Omitted"],
		]
			.map(
				([n, l]) =>
					'<div class="stat"><strong>' +
					n +
					"</strong><span>" +
					l +
					"</span></div>",
			)
			.join("") +
		'</div><div class="paper"><div class="bar">' +
		choices(
			delta.map((z, i) => i + 1 + " of " + delta.length + " · " + z.title),
			change,
			"change",
		) +
		'<span class="tag">' +
		x(verdict[a.retention]) +
		"</span></div><h2>" +
		x(s.title) +
		"</h2><small>" +
		x(s.scope) +
		" · " +
		x(a.scope) +
		'</small><div class="evidence"><div class="eyebrow">Released statement</div><p>' +
		x(s.claim) +
		"</p></div>" +
		box(
			title +
				" • " +
				(a.anchor.start === s.span.start && a.anchor.end === s.span.end
					? "in the original passage"
					: "requires adjacent text"),
			a.claim,
		) +
		'<p class="legend">This entry provides no measurement of what changed for players. ' +
		(record.group === "cue"
			? "Selected by phrase screen."
			: "Selected as a control without a matching phrase.") +
		"</p>" +
		info(s) +
		'</div><p class="legend">Choose another game to compare twelve rationales, a missing condition and a previous cost. The 60 records were deliberately sampled. The Audit tab contains every decision, including rejected explanations.</p></div>'
	);
}
function examples() {
	const c = cases[example],
		hold = c.evidence.some((s) => hidden.has(s.id));
	const summary = hold
		? box(
				"Hypothesis withheld",
				"A cited source is under challenge. Restore the evidence below to view the original proposal. No shared records have been edited.",
				true,
			)
		: box("Design interpretation", c.hypothesis.distinction) +
			box("Proposed edit", c.hypothesis.proposal) +
			box("Check", c.hypothesis.check) +
			box("Still unproved", c.unresolved, true);
	const cards = c.evidence
		.map((s, i) => {
			const off = hidden.has(s.id);
			return (
				'<div class="evidence"><div class="bar"><span class="tag">' +
				x(s.role) +
				'</span><button data-source="' +
				i +
				'">' +
				(off ? "Restore" : "Challenge") +
				"</button></div><h3>" +
				x(s.title) +
				"</h3>" +
				(off
					? "<p>Withheld for this inspection.</p>"
					: "<p>" +
						x(s.claim) +
						"</p>" +
						(s.addition
							? box("Developer context • " + s.addition.scope, s.addition.claim)
							: "") +
						info(s)) +
				"</div>"
			);
		})
		.join("");
	return (
		'<div class="grid"><div><div class="choices">' +
		cases
			.map(
				(t, i) =>
					'<button data-case="' +
					i +
					'" aria-pressed="' +
					(i === example) +
					'">' +
					x(t.title) +
					"</button>",
			)
			.join("") +
		'</div><p class="legend">Six curated examples. Challenge any source to see which interpretation depends on it. Changes stay in this tab.</p></div><article><div class="eyebrow">Maker question ' +
		(example + 1) +
		" of " +
		cases.length +
		'</div><h2 class="fact">' +
		x(c.question) +
		'</h2><div id="proposal" aria-live="polite">' +
		summary +
		'</div><h3 class="evidence">Evidence · ' +
		c.evidence.length +
		" sources</h3>" +
		cards +
		"</article></div>"
	);
}
function audits() {
	const records = book[reading],
		s = records[row],
		p = book.counts.sample,
		on = reading === "changes";
	const rows = Object.entries(labels)
		.map(
			([k, label]) =>
				"<tr><td>" +
				label +
				"</td>" +
				["R", "A", "M", "O"].map((a) => "<td>" + p[k][a] + "</td>").join("") +
				"</tr>",
		)
		.join("");
	return (
		'<div class="stack"><article><h2>Source coverage</h2><p>Of 4,584 games with player evidence, 949 also have announcements, 184 have Wikipedia rules and 63 have all three. The sources can describe different mechanics, builds or players.</p>' +
		"<table><caption>One statement per grade · 48 per group</caption><thead><tr><th>Input</th><th>R</th><th>A</th><th>M</th><th>O</th></tr></thead><tbody>" +
		rows +
		'</tbody></table><p class="legend">R · Apparent rationale &nbsp; A · Situated player action &nbsp; M · Conditional mechanism &nbsp; O · Other. Both fields means condition and response. This single AI reading hid keys and source labels. It cannot verify the underlying event.</p></article>' +
		'<article><h2>Where context was lost</h2><p>2,345 of 2,346 announcement records matched the local archive. One AI reader checked 40 selected from 431 phrase matches and 20 from 1,914 controls. Nine and three contained specific reasons, respectively. Of nine omissions, five were inside the chosen span and four needed adjacent text.</p><p class="legend">These are selected examples, not a population estimate. Hashes check source identity. A reviewer must still check the meaning.</p></article>' +
		'<article id="records"><h2>Inspect individual judgments</h2><div class="bar"><button data-reading="changes" aria-pressed="' +
		on +
		'">60 context checks</button><button data-reading="statements" aria-pressed="' +
		!on +
		'">240 statement checks</button></div>' +
		choices(
			records.map((r, i) => i + 1 + " · " + r.title),
			row,
			"row",
		) +
		'<h3 class="fact">' +
		x(s.title) +
		"</h3><p>" +
		x(s.claim) +
		"</p>" +
		box(
			on ? s.group + " • " + s.location + " • " + s.retention : labels[s.group],
			on ? s.reading : notes[s.grade],
		) +
		info(s) +
		"</article></div>"
	);
}
function render() {
	document
		.querySelectorAll("[data-tab]")
		.forEach((b) => b.setAttribute("aria-pressed", b.dataset.tab === view));
	main.innerHTML =
		view === "examples"
			? examples()
			: view === "delta"
				? comparisons()
				: audits();
}
document.addEventListener("click", (e) => {
	const b = e.target.closest("button");
	if (!b) return;
	const d = b.dataset;
	if (d.tab) view = d.tab;
	if (d.case !== undefined) example = Number(d.case);
	if (d.reading) {
		reading = d.reading;
		row = 0;
	}
	if (d.source !== undefined) {
		const k = cases[example].evidence[Number(d.source)].id;
		if (hidden.has(k)) hidden.delete(k);
		else hidden.add(k);
		render();
		document.querySelector("#proposal").scrollIntoView({ block: "center" });
		return;
	}
	render();
	if (d.case !== undefined)
		document.querySelector("article").scrollIntoView({ block: "nearest" });
});
main.addEventListener("change", (e) => {
	const k = e.target.dataset.field;
	if (k === "row") row = Number(e.target.value);
	else if (k === "change") change = Number(e.target.value);
	else return;
	render();
	main.querySelector("select").focus({ preventScroll: true });
});
render();
