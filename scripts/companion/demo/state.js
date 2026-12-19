// One comparison has a stable assignment and one vote, including across refreshes.
const byId = (id) => document.getElementById(id);
const labels = ["A", "B"];
const flowers = ["poppy", "daisy", "bell"];
const storageKey = "funatlas-honey:" + pair + (hosted ? ":hosted" : ":file");

function startComparison() {
	const seed = crypto.getRandomValues(new Uint8Array(17));
	return {
		id: Array.from(seed.slice(1), (n) => n.toString(16).padStart(2, "0")).join(
			"",
		),
		first: seed[0] % 2,
		tab: "A",
		progress: { A: [], B: [] },
		completed: {},
		practiced: { A: false, B: false },
		vote: null,
		saved: false,
	};
}
function validPath(list) {
	return (
		Array.isArray(list) &&
		list.length <= 3 &&
		list.every((id) => flowers.includes(id))
	);
}
function loadComparison() {
	try {
		const item = JSON.parse(localStorage.getItem(storageKey));
		if (
			item &&
			/^[a-f0-9]{32}$/.test(item.id) &&
			[0, 1].includes(item.first) &&
			labels.includes(item.tab) &&
			labels.every(
				(label) =>
					validPath(item.progress[label]) &&
					typeof item.practiced[label] === "boolean" &&
					(!(label in item.completed) ||
						(validPath(item.completed[label]) &&
							item.completed[label].length === 3 &&
							item.practiced[label])),
			) &&
			typeof item.saved === "boolean" &&
			(item.vote === null
				? !item.saved
				: labels.every((t) => item.completed[t]) &&
					["A", "B", "tie"].includes(item.vote.choice) &&
					typeof item.vote.notes === "string" &&
					item.vote.notes.length <= 1000)
		)
			return item;
	} catch {
		// Browsers can disable file storage. Playing and voting still work in this tab.
	}
	return startComparison();
}
const study = loadComparison();
let persistent = true;
function remember() {
	try {
		localStorage.setItem(storageKey, JSON.stringify(study));
		persistent = true;
	} catch {
		persistent = false;
	}
}
function index(tab = study.tab) {
	return tab === "A" ? study.first : 1 - study.first;
}
function garden(history) {
	return rules[index()](history);
}
