"use strict";
// Public contract checker. Both game makers see and run these exact tests.
const { readFileSync } = require("node:fs");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const source = readFileSync("assets/garden.js", "utf8");
const flowers = ["poppy", "daisy", "bell"];
const context = vm.createContext(Object.create(null), {
	codeGeneration: { strings: false, wasm: false },
});
new vm.Script(source).runInContext(context, { timeout: 500 });
const simulate = new vm.Script(
	"JSON.stringify(garden(Object.freeze(JSON.parse(input))))",
);
const counts = { prefixes: 0, won: 0, lost: 0 };
function text(v, n) {
	assert.ok(
		typeof v === "string" &&
			v.trim().length &&
			v.length <= n &&
			!/[<>\n]/.test(v),
		"Use 1 to " + n + " readable characters. Got " + JSON.stringify(v),
	);
}
function run(history) {
	counts.prefixes++;
	context.input = JSON.stringify(history);
	const json = simulate.runInContext(context, { timeout: 300 });
	assert.equal(
		json,
		simulate.runInContext(context, { timeout: 300 }),
		"Non-repeatable state",
	);
	const r = JSON.parse(json);
	text(r.goal, 48);
	text(r.rule, 100);
	text(r.feedback, 88);
	assert.equal(r.tips.length, 3);
	for (const tip of r.tips) text(tip, 105);
	assert.ok(Array.isArray(r.meters) && [1, 2].includes(r.meters.length));
	assert.equal(new Set(r.meters.map((m) => m.name)).size, r.meters.length);
	for (const m of r.meters) {
		text(m.name, 10);
		assert.ok(Number.isInteger(m.value) && m.value >= 0 && m.value <= 99);
	}
	assert.equal(typeof r.win, "boolean");
	if (history.length === 3) {
		counts[r.win ? "won" : "lost"]++;
		return;
	}
	assert.ok(!r.win, "Only score at the end");
	for (const f of flowers) {
		text(r.moves[f], 32);
		run([...history, f]);
	}
}
run([]);
console.log(JSON.stringify(counts));
assert.ok(
	counts.won && counts.lost,
	"Make both winning and losing routes possible",
);
