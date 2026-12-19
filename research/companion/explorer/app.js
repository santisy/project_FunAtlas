const $ = (id) => document.getElementById(id);
const groups = {
	deckbuilder: "Roguelike deckbuilding",
	puzzle: "Puzzle",
	management: "Management",
	arcade: "Arcade",
	tabletop: "Tabletop",
	idle: "Idle",
};
const arms = {
	unaided: "Model alone",
	memory: "Model alone",
	plain: "BM25",
	companion: "FunAtlas",
	library: "FunAtlas",
	withheld: "Document withheld",
};
function lookupCounts(study, passes) {
	const rows = lab.studies[study];
	return ["unaided", "plain", "companion", "withheld"].map((name) => [
		arms[name],
		rows.filter((x) => passes(x.arms[name])).length,
	]);
}
function designCount(winner) {
	return lab.studies.design.filter((x) => x.category === winner).length;
}
function pairs(n) {
	return lab.studies.comparison.filter(
		(x) =>
			Object.values(x.arms).filter((a) => a.score.status === "answered")
				.length === n,
	).length;
}
const explanations = {
	fact: {
		label: "Model alone",
		measures: lookupCounts("fact", (arm) => arm.score.status === "correct"),
		caption: "Exact values recovered out of 120 dated changes",
		text: "We gave the game, date and wording with one missing value. In 101 cases the four available slots could hold every eligible note. Either index recovered the value. This tests a known lookup.",
		options: { correct: "Correct", incorrect: "Incorrect", unknown: "Unknown" },
	},
	player: {
		label: "Model alone",
		measures: lookupCounts("player", (arm) => arm.score.match),
		caption: "Recorded reactions matched by both graders out of 120 accounts",
		text: "The question names the game, mechanic and situation. Both search methods supplied the same records. Two Flash rubrics checked the response against one published account. A second reading found some overgenerous passes.",
		options: {
			matched: "Matched",
			other: "Different reaction",
			unknown: "Unknown",
		},
	},
	design: {
		label: "FunAtlas vs model alone",
		measures: [
			["FunAtlas preferred", designCount("companion")],
			["Model alone preferred", designCount("unaided")],
			["Unresolved", 120 - designCount("companion") - designCount("unaided")],
		],
		caption: "Both presentation orders had to agree on a winner",
		text: "The judge picked the first proposal in 464 of 685 valid comparisons across three pairs. Against the model alone, 56 judgments changed when we swapped the order. A reliable improvement in design advice has yet to be shown.",
		options: {
			companion: "FunAtlas preferred",
			unaided: "Model alone preferred",
			disagreement: "Order disagreement",
			"unassigned text": "Missing brief",
			"missing or invalid": "Missing judgment",
		},
	},
	comparison: {
		label: "Availability and support",
		measures: [
			["Both graded", pairs(2)],
			["Only one graded", pairs(1)],
			["Neither graded", pairs(0)],
		],
		caption: "Usable pairs out of 120 requests for a precedent",
		text: "The parser rejected a redundant field much more often for the model alone. Of the 61 complete pairs, 59 unaided comparisons and 52 with references passed the usefulness check. Forty of those 52 also passed both support checks. The full comparison is inconclusive.",
		options: {
			missing: "Missing at least one grade",
			supported: "Both graded, useful and supported reference",
			other: "Other complete pairs",
		},
	},
};
const fieldNames = {
	change: "Proposed change",
	reason: "Why it might work",
	alternative: "Another explanation",
	test: "Test",
	reject_if: "When to drop the idea",
	statement: "Historical claim",
	shared_decision: "Shared decision",
	difference: "What could differ",
};
const labels = {
	tie: "Tie",
	disagreement: "Order disagreement",
	"missing or invalid": "Missing or invalid",
	"unassigned text": "Missing brief",
};
let mode = "fact",
	filtered = [],
	position = 0;
function make(root, tag, text, cls) {
	const el = document.createElement(tag);
	if (cls) el.className = cls;
	if (text != null) el.textContent = text;
	root.append(el);
	return el;
}
function details(root, name) {
	const el = make(root, "details");
	make(el, "summary", name);
	return el;
}
function option(select, value, text) {
	make(select, "option", text).value = value;
}
function row(root, label, text) {
	const node = make(root, "p");
	make(node, "strong", label + " ");
	node.append(document.createTextNode(text));
}
function about() {
	const cfg = explanations[mode];
	const root = $("summary");
	root.replaceChildren();
	const chart = make(root, "div", null, "chart");
	for (const [label, value] of cfg.measures) {
		const line = make(chart, "div", null, "measure");
		make(line, "span", label);
		const meter = make(line, "meter");
		meter.min = 0;
		meter.max = 120;
		meter.value = value;
		meter.setAttribute("aria-label", label + " out of 120");
		make(line, "b", value);
	}
	const copy = make(root, "div");
	make(copy, "h2", cfg.caption);
	make(copy, "p", cfg.text);
	$("which").textContent = cfg.label;
	$("outcome").replaceChildren();
	option($("outcome"), "", "All results");
	for (const [key, title] of Object.entries(cfg.options))
		option($("outcome"), key, title);
	for (const k of Object.keys(explanations))
		$(k).setAttribute("aria-pressed", String(k === mode));
}
function source(root, key, name) {
	const s = lab.sources[key];
	const note = make(root, "section", null, "source");
	row(
		note,
		name,
		s.game + " · " + (s.recorded || "Undated").split("T")[0] + " · " + s.source,
	);
	make(note, "p", s.statement);
	make(note, "p", s.limit, "muted");
	const archive = details(note, "Check the source");
	if (s.version) row(archive, "Version", s.version);
	row(archive, "Record", key);
	row(archive, "Document SHA-256", s.digest);
	if (s.wiki) {
		row(archive, "Credit", s.wiki.credit);
		make(archive, "p", s.wiki.changes);
		if (s.wiki.history.startsWith("https://en.wikipedia.org/")) {
			const a = make(archive, "a", "Contributors ↗");
			a.href = s.wiki.history;
			a.target = "_blank";
			a.rel = "noopener noreferrer";
		}
		make(archive, "span", " · ");
		const lic = make(archive, "a", "CC BY-SA 4.0 ↗");
		lic.href = "https://creativecommons.org/licenses/by-sa/4.0/";
		lic.target = "_blank";
		lic.rel = "noopener noreferrer";
		make(archive, "br");
	}
	if (
		s.url &&
		/^https:\/\/(api\.steampowered\.com|store\.steampowered\.com|en\.wikipedia\.org|itch\.io)\//.test(
			s.url,
		)
	) {
		const a = make(archive, "a", "Open source location ↗");
		a.href = s.url;
		a.target = "_blank";
		a.rel = "noopener noreferrer";
	}
}
function actions(root, obj) {
	for (const [key, label] of Object.entries(fieldNames))
		if (obj[key]) row(root, label, obj[key]);
}
function showArm(root, name, arm) {
	const col = make(root, "section", null, "arm");
	make(col, "h3", arms[name]);
	const ans = JSON.parse(arm.original),
		s = arm.score;
	if (mode === "fact") {
		make(
			col,
			"p",
			ans.value === null ? "Unknown" : String(ans.value),
			"number",
		);
		make(col, "p", s.status + " · " + ans.confidence + " confidence", "status");
	} else if (mode === "player") {
		make(col, "p", ans.outcome ?? "Unknown", "response");
		make(
			col,
			"p",
			s.status === "unknown"
				? "Unknown"
				: s.match
					? "Both graders accepted"
					: s.disagreement
						? "Graders disagreed"
						: "Neither grader accepted",
			"status",
		);
	} else if (mode === "design") {
		actions(col, ans);
		if (arm.keys.length)
			row(
				col,
				"References marked as used",
				ans.used.length ? ans.used.join(", ") : "None",
			);
	} else {
		if (s.status === "answered") {
			make(
				col,
				"p",
				s.useful
					? "Passed both usefulness checks"
					: "Did not pass both usefulness checks",
				"status",
			);
			if (name === "library")
				make(
					col,
					"p",
					s.supported
						? "Passed both support checks"
						: "Did not pass both support checks",
					"status",
				);
			else make(col, "p", "Historical claim not verified.", "muted");
		} else
			make(
				col,
				"p",
				arm.decoded
					? "Ungraded. Readable after the parser fix."
					: "Invalid reply. No grade.",
				"warning",
			);
		if (arm.decoded) {
			if (name === "library") {
				const key = arm.keys[Number(ans.example.id.slice(1)) - 1];
				source(col, key, "Selected example");
			} else {
				row(col, ans.example.game, arm.decoded.statement);
			}
			actions(col, arm.decoded.comparison);
		}
	}
	if (arm.keys.length) {
		const list = details(col, "What the model saw (" + arm.keys.length + ")");
		arm.keys.forEach((key, i) => source(list, key, "R" + (i + 1)));
	}
	const raw = details(col, "Original reply and grading record");
	make(raw, "pre", arm.original);
	if (s) make(raw, "pre", JSON.stringify(s, null, 2));
	row(raw, "Request SHA-256", arm.request);
	row(raw, "Duration", arm.milliseconds + " ms");
	make(raw, "pre", JSON.stringify(arm.usage, null, 2));
}
function showJudgments(root, votes) {
	const summary = make(root, "div", null, "votes");
	for (const [pair, s] of Object.entries(votes)) {
		const block = make(summary, "div");
		make(
			block,
			"h3",
			pair
				.split("-")
				.map((x) => arms[x])
				.join(" vs "),
		);
		make(block, "p", arms[s.result] || labels[s.result] || s.result, "status");
		for (const o of s.orders) {
			const decision = o.decision;
			const verdict = decision ? arms[decision.better] || "Tie" : "Missing";
			row(block, arms[o.first] + " first →", verdict);
		}
		if (s.repeat_rule_flags.length)
			row(
				block,
				"Rule flags in both orders",
				s.repeat_rule_flags.map((x) => arms[x]).join(", "),
			);
	}
}
function show() {
	const root = $("case");
	root.replaceChildren();
	$("prev").disabled = $("next").disabled = !filtered.length;
	$("list").disabled = !filtered.length;
	$("progress").textContent = filtered.length
		? position + 1 + " of " + filtered.length
		: "0 of 0";
	if (!filtered.length) {
		make(
			root,
			"p",
			"No cases match these filters. Change the search or select another group.",
		);
		return;
	}
	$("list").selectedIndex = position;
	const item = filtered[position],
		t = item.task;
	const hash = "#" + mode + "/" + t.id;
	try {
		if (location.hash !== hash) history.replaceState(null, "", hash);
	} catch {
		/* Some file viewers disable local history. */
	}
	make(root, "p", groups[t.genre] + "   /   " + t.id, "id");
	make(root, "h2", t.game || "Original design brief");
	if (mode === "fact") row(root, t.date, t.cue);
	else if (mode === "player") {
		row(root, "Mechanic", t.mechanic);
		row(root, "Condition", t.condition);
	} else
		make(
			root,
			"p",
			t.text ||
				"The author returned six briefs for five slots. All five slots remain unresolved.",
			"brief",
		);
	if (!Object.keys(item.arms).length) return;
	if (mode === "design") showJudgments(root, item.votes);
	if (t.key) source(root, t.key, "Published paraphrase");
	const cols = make(root, "div", null, "arms " + mode);
	const order =
		mode === "comparison"
			? ["memory", "library"]
			: ["unaided", "companion", "plain", "withheld"];
	for (const key of order)
		if (item.arms[key]) showArm(cols, key, item.arms[key]);
	if (t.key)
		make(
			root,
			"p",
			"The withdrawal condition removes all records from the matching document and rebuilds search. The model still receives the original question.",
			"muted",
		);
}
function filter(target) {
	const query = $("find").value.trim().toLowerCase();
	const category = $("outcome").value,
		group = $("group").value;
	filtered = lab.studies[mode].filter(
		(x) =>
			(!category || x.category === category) &&
			(!group || x.task.genre === group) &&
			[
				x.task.id,
				x.task.game,
				x.task.cue,
				x.task.mechanic,
				x.task.condition,
				x.task.text,
			]
				.join(" ")
				.toLowerCase()
				.includes(query),
	);
	$("list").replaceChildren();
	for (const { task: t } of filtered)
		option(
			$("list"),
			t.id,
			t.id + " · " + (t.game || t.text || "Missing brief").slice(0, 70),
		);
	position = Math.max(
		0,
		filtered.findIndex((x) => x.task.id === target),
	);
	show();
}
function openStudy(name, id) {
	mode = name;
	$("find").value = $("group").value = "";
	about();
	filter(id);
}
function fromLink() {
	const [name, id] = location.hash.slice(1).split("/");
	openStudy(Object.hasOwn(explanations, name) ? name : "fact", id);
}
for (const [id, name] of Object.entries(groups)) option($("group"), id, name);
for (const key of Object.keys(explanations))
	$(key).onclick = () => openStudy(key);
for (const id of ["group", "find", "outcome"]) $(id).oninput = () => filter();
$("list").onchange = () => {
	position = $("list").selectedIndex;
	show();
};
$("prev").onclick = () => {
	position = (position + filtered.length - 1) % filtered.length;
	show();
};
$("next").onclick = () => {
	position = (position + 1) % filtered.length;
	show();
};
$("edition").textContent = "Reference edition " + lab.edition;
window.addEventListener("hashchange", fromLink);
fromLink();
