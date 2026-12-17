/** Small deterministic example. Only the exported observations and choices cross the boundary. */
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { createExplorer } from "./choices.mjs";

const hash = (value) => createHash("sha256").update(value).digest("hex");
const code = hash(readFileSync(new URL(import.meta.url)));
const scenarios = ["route-one", "route-two"];

function courier(scenario, prefix, read) {
	const gate = scenario === "route-one" ? "lake" : "ridge";
	if (!prefix.length) return { seen: `Stamp for ${gate}`, moves: ["load"] };
	if (prefix.length === 1) {
		return {
			seen: read("repeat-address") ? `Drop at ${gate}` : "Pick a gate",
			moves: ["lake", "ridge"],
		};
	}
	return prefix.at(-1) === gate ? "win" : "loss";
}

const examine = createExplorer(courier);
function version(value) {
	const inputs = { "repeat-address": value };
	const build = hash(JSON.stringify([code, inputs]));
	return examine({ code, build, inputs, scenarios }).study;
}

const edit = {
	before: version(false),
	after: version(true),
	previous: 0,
	preserve: ["menus", "outcomes"],
};
process.stdout.write(`${JSON.stringify({ edit })}\n`);
