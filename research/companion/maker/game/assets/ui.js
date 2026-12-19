"use strict";
(() => {
	const $ = (id) => document.getElementById(id);
	const ids = ["poppy", "daisy", "bell"];
	const names = { poppy: "Poppy", daisy: "Daisy", bell: "Bluebell" };
	let past = [];
	$("bee").innerHTML = GardenArt.bee;
	$("hills").innerHTML = GardenArt.hills;
	$("sky").innerHTML = GardenArt.sky;
	function add(parent, tag, text, cls) {
		const el = document.createElement(tag);
		if (text !== null) el.textContent = text;
		if (cls) el.className = cls;
		parent.append(el);
		return el;
	}
	function state() {
		const r = garden([...past]);
		const phase = past.length === 3 ? (r.win ? "won" : "lost") : "play";
		return {
			stage: 1,
			turn: past.length + 1,
			phase,
			history: past.slice(),
			meters: Object.fromEntries(r.meters.map((m) => [m.name, m.value])),
			actions: phase === "play" ? ids.slice() : [],
			summary: r.goal + " " + r.rule + " " + r.feedback,
		};
	}
	function draw() {
		const r = garden([...past]),
			done = past.length === 3;
		$("goal").textContent = r.goal;
		$("rule").textContent = r.rule;
		$("message").textContent = done
			? past.map((i) => names[i]).join(" → ")
			: r.feedback;
		$("steps").replaceChildren();
		ids.forEach((_, i) =>
			add(
				$("steps"),
				"i",
				null,
				"dot " +
					(i < past.length ? "done" : i === past.length ? "current" : ""),
			),
		);
		add(
			$("steps"),
			"strong",
			done ? "All 3 visits complete" : "Visit " + (past.length + 1) + " of 3",
		);
		$("meters").replaceChildren();
		for (const { name, value } of r.meters) {
			const box = add($("meters"), "div", null, "metric");
			add(box, "span", name);
			add(box, "strong", value).dataset.meter = name;
		}
		$("tips").replaceChildren();
		r.tips.forEach((t) => add($("tips"), "li", t));
		$("end").hidden = !done;
		$("choices").hidden = done;
		$("guide").hidden = done;
		if (done) {
			$("verdict").textContent = r.win ? "Sweet success!" : "So close!";
			$("detail").textContent = r.feedback;
			$("again").focus({ preventScroll: true });
		} else {
			for (const id of ids) $(id + "-effect").textContent = r.moves[id];
		}
	}
	function act(id) {
		if (past.length >= 3 || !ids.includes(id) || $("how").open) return false;
		past.push(id);
		draw();
		return true;
	}
	function reset() {
		$("how").close();
		past = [];
		draw();
	}
	ids.forEach((id, i) => {
		const b = add($("choices"), "button", null, "flower");
		b.type = "button";
		b.dataset.action = id;
		b.innerHTML = GardenArt.flower(id);
		add(b, "span", i + 1, "shortcut").setAttribute("aria-hidden", "true");
		add(b, "strong", names[id]);
		add(b, "span", "", "effect").id = id + "-effect";
		b.onclick = () => act(id);
	});
	["Check the goal", "Visit a flower", "Use all 3 visits"].forEach(
		(text, i) => {
			const tag = add($("guide"), "span", null);
			add(tag, "b", i + 1);
			tag.append(document.createTextNode(text));
		},
	);
	$("restart").onclick = $("again").onclick = reset;
	$("help").onclick = () => $("how").showModal();
	document.addEventListener("keydown", (e) => {
		if (e.ctrlKey || e.altKey || e.metaKey || e.repeat) return;
		if (e.key === "?") $("how").open ? $("how").close() : $("how").showModal();
		if (["1", "2", "3"].includes(e.key)) act(ids[Number(e.key) - 1]);
	});
	window.gameQA = { state, act, reset };
	reset();
})();
