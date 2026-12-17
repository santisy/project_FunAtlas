import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { writeFileSync } from "node:fs";
import { createExplorer } from "../../../examples/agent-bridge/choices.mjs";

const fields = [
	"meter",
	"base",
	"switch",
	"free",
	"price",
	"bonus",
	"shield",
	"quota",
	"coda",
	"unused",
];
const scenarios = ["0", "1", "2", "3"];
const hash = (x) => createHash("sha256").update(x).digest("hex");

function game(name, path, read) {
	const i = Number(name);
	const value = (n) => (read(n) + i) % 5;
	if (!path.length) {
		const budget = value("meter");
		return {
			seen: String(budget),
			moves: value("switch") ? ["rest", "press"] : ["rest"],
		};
	}
	if (path[0] === "rest") {
		const base = value("base");
		if (!base) return "loss";
		if (path.length === 1)
			return { seen: `Store ${base}`, moves: ["leave", "guard"] };
		return path[1] === "guard" && value("shield") > 1
			? "win"
			: value("coda")
				? "loss"
				: "unknown";
	}
	const price = value("free") ? value("price") : 0;
	if (value("meter") < price) return "loss";
	if (path.length === 1)
		return { seen: `Point ${value("bonus")}`, moves: ["flip", "bank"] };
	const points = value("bonus") + (path[1] === "flip" ? value("coda") : 1);
	if (points >= value("quota")) return "win";
	if (path.length === 2 && value("shield") >= 2)
		return { seen: "Last", moves: ["spend", "fold"] };
	return path[2] === "spend" && points + value("base") >= value("quota")
		? "win"
		: "loss";
}

// Independent exhaustive DFS. No worklist, memo entry, stored rank or trace from the adapter.
function reference(s, inputs, path = [], lookup = null) {
	const data = game(s, path, (key) => {
		if (lookup) lookup.add(key);
		return inputs[key];
	});
	if (typeof data === "string") return data;
	return [
		data.seen,
		...data.moves
			.sort()
			.map((a) => [a, reference(s, inputs, [...path, a], lookup)]),
	];
}
function tree(nodes, pos = 0) {
	const n = nodes[pos];
	return (
		n.outcome ?? [
			n.seen,
			...Object.keys(n.moves)
				.sort()
				.map((a) => [a, tree(nodes, n.moves[a])]),
		]
	);
}
function firstRoute(inputs) {
	const keys = new Set(),
		path = [];
	while (true) {
		const n = game("0", path, (k) => {
			keys.add(k);
			return inputs[k];
		});
		if (typeof n === "string") return keys;
		path.push(n.moves[0]);
	}
}
const summary = {
	projects: 4096,
	transitions: 0,
	states: 0,
	ran: 0,
	reused: 0,
	changed: 0,
	missedByFirstRoute: 0,
	staleIfHidden: 0,
	detectedByCheck: 0,
	unrelated: 0,
	incorrect: 0,
	exactTrees: 0,
};
const archive = createHash("sha256");
const cases = [];
for (let seed = 0; seed < summary.projects; seed++) {
	const code = hash(String(seed));
	let n = (seed * 137 + 71) >>> 0;
	const draw = () => {
		n = (Math.imul(n, 1664525) + 1013904223) >>> 0;
		return (n >>> 7) % 5;
	};
	const inputs = Object.fromEntries(fields.map((k) => [k, draw()]));
	const run = createExplorer(game);
	const options = { scenarios, inputs, code, mode: "incremental" };
	let previous = run(options);
	const events = [];
	for (let j = 0; j < fields.length; j++) {
		const key = fields[(j + seed) % fields.length];
		const path = firstRoute(inputs);
		inputs[key] = (inputs[key] + 1 + (draw() % 4)) % 5;
		const now = run(options);
		const observed = new Set();
		const cold = scenarios.map((name) => reference(name, inputs, [], observed));
		const output = now.study.scenarios.map((s) => tree(s.nodes));
		assert.deepEqual(now.requires, [...observed].sort());
		const changed =
			JSON.stringify(now.study) !== JSON.stringify(previous.study);
		if (changed) {
			summary.changed++;
			if (!path.has(key)) summary.missedByFirstRoute++;
		}
		if (!previous.requires.includes(key)) {
			assert.equal(now.counts.executed, 0);
			summary.unrelated++;
		}
		if (JSON.stringify(cold) !== JSON.stringify(output)) summary.incorrect++;
		for (let i = 0; i < cold.length; i++)
			summary.exactTrees += Number(
				JSON.stringify(cold[i]) === JSON.stringify(output[i]),
			);
		summary.transitions++;
		summary.ran += now.counts.executed;
		summary.reused += now.counts.reused;
		summary.states += now.counts.states;
		events.push([
			key,
			Number(changed),
			Number(path.has(key)),
			now.counts.states,
			now.counts.reused,
			hash(JSON.stringify(output)),
		]);
		previous = now;
	}
	const old = inputs.meter;
	// A caller reads the meter from a closure without declaring the dependency.
	const hidden = createExplorer((s, p, read) =>
		game(s, p, (k) => (k === "meter" ? inputs.meter : read(k))),
	);
	hidden(options);
	inputs.meter = (old + 1) % 5;
	const cheated = hidden(options);
	const honest = scenarios.map((name) => reference(name, inputs));
	const incorrect =
		JSON.stringify(honest) !==
		JSON.stringify(cheated.study.scenarios.map((s) => tree(s.nodes)));
	summary.staleIfHidden += Number(incorrect);
	try {
		hidden({ ...options, mode: "check" });
	} catch (e) {
		if (!String(e).includes("Inconsistent replay")) throw e;
		summary.detectedByCheck++;
	}
	archive.update(JSON.stringify(events));
	cases.push(events);
}
summary.events = archive.digest("hex");
console.log(JSON.stringify(summary));
if (process.argv[2])
	writeFileSync(process.argv[2], JSON.stringify({ summary, cases }), {
		flag: "wx",
	});
assert.equal(summary.incorrect, 0);
assert.equal(summary.exactTrees, summary.transitions * 4);
assert.equal(summary.detectedByCheck, summary.staleIfHidden);
