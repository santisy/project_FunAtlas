import assert from "node:assert/strict";
import { test } from "node:test";
import { createExplorer } from "./choices.mjs";

const code = "a".repeat(64);
const start = {
	scenarios: ["first", "second"],
	inputs: { cap: 2, price: 1, rule: true, decoy: 4 },
	code,
};
function sample(s, path, get) {
	if (!path.length)
		return {
			seen: `Cost ${get("price")}`,
			moves: get("rule") ? ["win", "spend"] : ["win"],
		};
	if (path[0] === "win") return s === "first" ? "win" : "unknown";
	if (path.length === 1 && get("cap") >= get("price"))
		return { seen: "At the gate", moves: ["go"] };
	return path.length === 2 ? "win" : "loss";
}

test("Replay every state by default, preserve only executed reads and catch new branches", () => {
	const play = createExplorer(sample);
	const old = play(start);
	assert.deepEqual(old.requires, ["cap", "price", "rule"]);
	assert.deepEqual(old.counts, {
		states: 8,
		reused: 0,
		executed: 8,
		checks: 8,
		unknown: 1,
	});
	old.study.scenarios[0].nodes[0].moves.go = 999;
	const replay = play({ ...start, inputs: { ...start.inputs, decoy: 20 } });
	assert.equal(replay.counts.reused, 8);
	assert.equal(replay.counts.checks, 8);
	assert.equal(replay.study.scenarios[0].nodes[0].moves.go, undefined);
	const cheap = play({
		...start,
		inputs: { ...start.inputs, price: 3 },
		mode: "incremental",
	});
	assert.equal(cheap.counts.checks, 0);
	assert.equal(cheap.counts.reused, 2);
	assert.equal(cheap.counts.executed, 4);
	assert.equal(cheap.study.scenarios[0].nodes.length, 3);
	const small = play({ ...start, inputs: { ...start.inputs, rule: false } });
	assert.deepEqual(small.requires, ["price", "rule"]);
	const expanded = play(start);
	assert.deepEqual(expanded.study, replay.study);
	assert.equal(expanded.counts.reused, 2);
	assert.equal(play({ ...start, mode: "replay" }).counts.reused, 0);
	assert.equal(play({ ...start, code: "f".repeat(64) }).counts.reused, 0);
});

test("Explicit counts, inputs and boundaries", () => {
	for (const invalid of [
		{ build: "unverified" },
		{ code: null },
		{ scenarios: [] },
		{ scenarios: ["a", "a"] },
		{ scenarios: Array.from({ length: 65 }, (_, i) => String(i)) },
		{ inputs: {} },
		{ inputs: { ...start.inputs, other: {} } },
		{ inputs: { ...start.inputs, cost: NaN } },
		{ budget: 7 },
		{ budget: 8193 },
		{ budget: 1 },
		{ mode: "skip" },
	])
		assert.throws(() => createExplorer(sample)({ ...start, ...invalid }));
	for (const bad of [
		undefined,
		"lost",
		{ seen: "", moves: ["k"] },
		{ seen: "abc", moves: [] },
		{ seen: "fine", moves: ["x", "x"] },
		{ seen: "a".repeat(97), moves: ["pick"] },
		{ seen: "\u000B", moves: ["go"] },
		{ seen: "fine", moves: ["__proto__"] },
		{ seen: "fine", moves: ["go"], seed: "leak" },
		{ seen: "fine", moves: Array.from({ length: 17 }, (_, i) => String(i)) },
	])
		assert.throws(() => createExplorer(() => bad)(start));
	assert.throws(
		() => createExplorer(() => ({ seen: "loop", moves: ["next"] }))(start),
		/budget/,
	);
});

test("Read checks expose behavior outside declared inputs", () => {
	let toggled = false;
	assert.throws(
		() =>
			createExplorer(() => {
				toggled = !toggled;
				return toggled ? "win" : "loss";
			})(start),
		/Inconsistent/,
	);
	let shadow = 0;
	const play = createExplorer(() => (shadow === 0 ? "win" : "loss"));
	play(start);
	shadow = 1;
	assert.throws(() => play(start), /Inconsistent/);
	const cold = play(start);
	assert.equal(cold.counts.reused, 0);
	assert.equal(cold.study.scenarios[0].nodes[0].outcome, "loss");
});

test("Switching the rule read invalidates a memo even when the immediate outcome is unchanged", () => {
	const read = createExplorer((_, __, get) =>
		get(get("rule") ? "cap" : "price") === 3 ? "win" : "loss",
	);
	read(start);
	const next = read({ ...start, inputs: { ...start.inputs, rule: false } });
	assert.deepEqual(next.requires, ["price", "rule"]);
	assert.equal(next.counts.reused, 0);
	const changed = read({
		...start,
		inputs: { ...start.inputs, rule: false, price: 3 },
		mode: "incremental",
	});
	assert.equal(changed.study.scenarios[0].nodes[0].outcome, "win");
});
