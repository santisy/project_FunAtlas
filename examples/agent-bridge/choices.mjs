/**
 * Run a trusted, deterministic game adapter on the maker's own machine.
 * Send only result.study to inspect_choice_space. No game code runs on the server.
 */

const actionCode = /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/;
const ruleName = /^[a-z][a-z0-9-]{0,59}$/;
const digest = /^[a-f0-9]{64}$/;
const outcomes = new Set(["win", "loss", "unknown"]);

function requireValue(condition, message) {
	if (!condition) throw new Error(message);
}

function validateNames(names, limit, label) {
	requireValue(
		Array.isArray(names) &&
			names.length > 0 &&
			names.length <= limit &&
			new Set(names).size === names.length &&
			names.every((x) => typeof x === "string" && actionCode.test(x)),
		`Supply distinct ${label} within the study limits.`,
	);
}

function snapshot(inputs) {
	requireValue(
		inputs !== null && typeof inputs === "object" && !Array.isArray(inputs),
		"Expected named rules.",
	);
	const values = new Map(Object.entries(inputs));
	for (const [key, v] of values) {
		requireValue(ruleName.test(key), "Use a short lower-case rule name.");
		requireValue(
			typeof v === "string" || typeof v === "boolean" || Number.isFinite(v),
			"Rules must be finite numbers, strings or booleans.",
		);
	}
	return values;
}

function normalize(input) {
	if (outcomes.has(input)) return { outcome: input };
	requireValue(
		input &&
			typeof input === "object" &&
			Object.keys(input).sort().join(",") === "moves,seen",
		"Expected a visible choice or an outcome.",
	);
	const { seen, moves } = input;
	requireValue(
		typeof seen === "string" &&
			seen.trim() &&
			Array.from(seen).length <= 96 &&
			Array.from(seen).every(
				(c) => c.charCodeAt(0) >= 32 && c.charCodeAt(0) !== 127,
			),
		"Expected a nonempty visible token of at most 96 characters.",
	);
	validateNames(moves, 16, "moves");
	return { seen, moves: [...moves].sort() };
}

function run(adapter, scenario, prefix, values) {
	const used = new Set();
	const read = (name) => {
		requireValue(values.has(name), "Read of an undeclared rule.");
		used.add(name);
		return values.get(name);
	};
	const node = normalize(adapter(scenario, Object.freeze([...prefix]), read));
	return { node, used: [...used].sort() };
}

function clean(previous, current, entry) {
	return entry?.used.every(
		(k) => current.has(k) && Object.is(current.get(k), previous.get(k)),
	);
}

/**
 * The adapter accepts (scenario, actionPrefix, readRule). The names, action
 * prefix and values returned by readRule must completely determine the reply.
 * Return "win", "loss", "unknown", or {seen, moves}. Represent an unresolved
 * frontier as "unknown" explicitly. Recreate the explorer for different code.
 */
export function createExplorer(adapter) {
	requireValue(
		typeof adapter === "function",
		"Expected a synchronous game adapter.",
	);
	let previous;
	return function explore({
		scenarios,
		inputs,
		code,
		build,
		mode = "check",
		budget = 8192,
	}) {
		requireValue(
			["check", "incremental", "replay"].includes(mode),
			"Unexpected replay mode.",
		);
		requireValue(
			Number.isInteger(budget) && budget > 0 && budget <= 8192,
			"Invalid state budget.",
		);
		requireValue(
			typeof code === "string" && digest.test(code),
			"Supply a code and fixture SHA-256.",
		);
		requireValue(
			build === undefined || (typeof build === "string" && digest.test(build)),
			"Invalid build digest.",
		);
		validateNames(scenarios, 64, "scenarios");
		const values = snapshot(inputs);
		const cached = mode !== "replay" && previous?.code === code;
		const entries = new Map(),
			used = new Set();
		const study = { scenarios: [] };
		if (build !== undefined) study.build = build;
		const counts = { states: 0, executed: 0, reused: 0, checks: 0, unknown: 0 };
		let room = budget - scenarios.length;
		requireValue(room >= 0, "No room for every scenario.");
		for (const name of [...scenarios]) {
			const queue = [[]],
				nodes = [];
			for (const path of queue) {
				const key = JSON.stringify([name, path]);
				const old = cached ? previous.entries.get(key) : undefined;
				const reuse = old && clean(previous.values, values, old);
				const row = reuse ? old : run(adapter, name, path, values);
				if (mode === "check") {
					const test = run(adapter, name, path, values);
					// A hidden change can corrupt other paths too. Discard the entire memo.
					if (JSON.stringify(row) !== JSON.stringify(test)) {
						previous = undefined;
						throw new Error(
							"Inconsistent replay. Check hidden state, seeds and untracked inputs.",
						);
					}
					counts.checks++;
				}
				counts.states++;
				if (reuse) counts.reused++;
				else counts.executed++;
				entries.set(key, row);
				for (const k of row.used) used.add(k);
				if ("outcome" in row.node) {
					counts.unknown += Number(row.node.outcome === "unknown");
					nodes.push({ outcome: row.node.outcome });
				} else {
					const { seen, moves } = row.node;
					requireValue(
						path.length < 32 && room >= moves.length,
						"Export exceeds its budget. Mark a frontier unknown explicitly.",
					);
					room -= moves.length;
					const edges = moves.map((move) => [
						move,
						queue.push([...path, move]) - 1,
					]);
					nodes.push({ seen, moves: Object.fromEntries(edges) });
				}
			}
			study.scenarios.push({ name, nodes });
		}
		previous = { code, values, entries };
		return { study, requires: [...used].sort(), counts };
	};
}
