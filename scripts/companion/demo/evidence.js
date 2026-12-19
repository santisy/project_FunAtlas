// Only public notes, reproducible commands' fingerprints and structured tool
// traffic enter this view. All transcript text is untrusted.
function element(parent, tag, text, css) {
	const node = document.createElement(tag);
	if (text !== null) node.textContent = text;
	if (css) node.className = css;
	parent.append(node);
	return node;
}
function fold(parent, title, css) {
	const node = element(parent, "details", null, css);
	element(node, "summary", title);
	return node;
}
function raw(parent, title, obj) {
	const node = fold(parent, title, "raw");
	element(
		node,
		"pre",
		typeof obj === "string" ? obj : JSON.stringify(obj, null, 2),
	);
}
function showExchange(parent, { event, reply }, n) {
	const titles = {
		project_history: "Check project history",
		set_project_brief: "Set the goal",
		consult_design: "Ask for examples",
		inspect_evidence: "Check the source",
		challenge_reference: "Question an example",
		record_decision: "Record a decision",
		playtest_game: event.arguments.compare_to
			? "Replay the same routes"
			: "Test the draft",
	};
	const args = event.arguments;
	const node = fold(parent, n + " · " + titles[event.tool], "exchange");
	const time = event.time.slice(11, 19);
	element(
		node,
		"small",
		event.tool +
			" · " +
			time +
			" UTC · " +
			event.duration_ms +
			" ms · " +
			event.status,
	);
	switch (event.tool) {
		case "consult_design":
			node.open = true;
			element(node, "p", args.question, "request");
			element(
				node,
				"p",
				"FunAtlas returned " +
					reply.references.length +
					" references. The maker interpreted them locally.",
			);
			for (const ref of reply.references) {
				const item = fold(node, ref.game + " · " + ref.source, "ref");
				element(item, "p", ref.statement);
				element(item, "p", ref.limit, "caveat");
			}
			break;
		case "inspect_evidence":
			element(node, "h5", reply.evidence.game);
			element(node, "p", reply.evidence.statement);
			element(node, "p", reply.evidence.limit, "caveat");
			break;
		case "challenge_reference":
			node.open = true;
			element(node, "p", args.challenge.observation, "request");
			element(
				node,
				"p",
				"The note was set aside in this session. It went to private review.",
			);
			break;
		case "record_decision":
			element(node, "p", args.decision.change, "request");
			element(node, "p", args.decision.rationale);
			element(node, "h5", "What to test");
			element(node, "p", args.decision.test);
			element(node, "h5", "When to reconsider");
			element(node, "p", args.decision.reconsider_if);
			break;
		case "playtest_game":
			element(
				node,
				"p",
				reply.observed.verified_routes +
					" routes checked twice. " +
					reply.observed.won +
					" wins and " +
					reply.observed.lost +
					" losses.",
			);
			element(
				node,
				"p",
				reply.interpretation.interpretation +
					" " +
					reply.interpretation.next_test,
			);
			break;
		case "set_project_brief":
			element(node, "p", args.brief.goal);
			break;
		case "project_history":
			element(
				node,
				"p",
				reply.maker_proposals.length + " saved proposals in this project.",
			);
			break;
	}
	raw(node, "Original request", args);
	raw(node, "Full structured reply", reply);
}
function showColumn(columns, tab) {
	const game = data.records[index(tab)];
	const { summary } = game;
	const final = summary.final;
	const col = element(columns, "article", null, "maker");
	col.setAttribute("tabindex", "0");
	col.setAttribute("aria-label", "Test " + tab + " maker log");
	const heading = element(col, "h3", null);
	element(heading, "span", "Test " + tab);
	element(
		heading,
		"strong",
		summary.enabled ? "With FunAtlas" : "Without FunAtlas",
	);
	const path = study.completed[tab];
	const r = rules[index(tab)](path);
	element(
		col,
		"p",
		"Your first round · " +
			path
				.map((id) => ({ poppy: "Poppy", daisy: "Daisy", bell: "Bluebell" })[id])
				.join(" → "),
		"route",
	);
	element(col, "p", r.feedback);
	const calls = Object.values(summary.calls).reduce((a, b) => a + b, 0);
	element(
		col,
		"p",
		calls +
			" FunAtlas calls · " +
			summary.previews +
			" previews · " +
			summary.command_exits.length +
			" failed shell " +
			(summary.command_exits.length === 1 ? "command" : "commands"),
		"counts",
	);
	element(
		col,
		"p",
		summary.enabled
			? "Codex consulted the local library, checked sources and tested a draft. No hosted writer was used."
			: "Codex used the shared preview tool and its own judgment. Generic tool discovery returned no specialist.",
	);
	const jumps = element(col, "div", null, "jumps");
	const jump = (title, section) => {
		const button = element(jumps, "button", title);
		button.type = "button";
		button.onclick = () => {
			const target = col.querySelector(section);
			target.scrollIntoView({ block: "start" });
			target.tabIndex = -1;
			target.focus({ preventScroll: true });
		};
	};
	jump("Revision", ".phase + .phase");
	if (summary.enabled) jump("Questions", ".exchange[open]");
	jump("Report", ".download");
	let step = 0;
	game.phases.forEach((phase, i) => {
		const block = element(col, "section", null, "phase");
		element(block, "h4", i === 0 ? "Draft" : "Revision");
		raw(block, "Original prompt", data.prompts[i]);
		const text = element(block, "div", null, "note");
		element(text, "h5", "Maker’s public note");
		element(text, "p", phase.edited.replaceAll("**", "").replaceAll("`", ""));
		const check = phase.events.filter((e) => e.tool === "preview_game").length;
		const commands = phase.events.filter((e) => e.kind === "commandExecution");
		const failures = commands.filter((e) => e.exit_code !== 0).length;
		element(
			block,
			"p",
			Math.round(phase.seconds) +
				" seconds · " +
				check +
				" previews · " +
				commands.length +
				" commands (" +
				failures +
				" failed)",
			"caveat",
		);
		if (phase.exchanges.length) element(block, "h5", "The conversation");
		for (const exchange of phase.exchanges)
			showExchange(block, exchange, ++step);
		raw(block, "Event log and fingerprints", phase.events);
	});
	element(col, "h4", "Independent check");
	element(
		col,
		"p",
		"All 27 routes ran twice in a browser. " +
			final.public_tests.won +
			" routes won and " +
			final.public_tests.lost +
			" lost. A route count cannot measure enjoyment.",
	);
	const download = element(
		col,
		"a",
		"Download Test " + tab + " report",
		"download",
	);
	download.download = "Honey-Hop-" + tab + "-report.html";
	download.href = "data:text/html;base64," + game.report;
	raw(col, "Final rule file and SHA-256", final.rules + "\n\n" + game.source);
}
function showEvidence() {
	const root = byId("evidence");
	if (study.vote.notes) element(root, "p", study.vote.notes, "voter-note");
	element(
		root,
		"p",
		"Two independent Codex sessions used " +
			data.model +
			" in CLI " +
			data.cli +
			". Both received the same starter game, artwork, time limits and prompts. We added the same practice flow and voting controls after delivery. The final rules are unchanged.",
		"setup",
	);
	const art = fold(root, "Shared art reference", "art");
	const picture = element(art, "img", null);
	picture.alt = "The original Honey Hop reference screen shown to both makers.";
	picture.src = "data:image/png;base64," + data.picture;
	const columns = element(root, "div", null, "columns");
	for (const tab of labels) showColumn(columns, tab);
	raw(root, "Font credits and license", data.license);
}
