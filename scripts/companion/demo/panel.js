// Keep the original board, keystrokes and rule functions. Intercept only the
// practice move, dialog input, navigation, and the end of an official round.
const { state, act, reset } = window.gameQA;
const buttons = [...document.querySelectorAll(".flower")];
const next = byId("continue");
const ballot = byId("ballot");
const results = byId("results");
const vote = byId("vote");
let practicePicked = false;
let retryTimer = null;
let posting = false;
let refusal = "";
const practice = () => !study.practiced[study.tab];
const canVote = () => labels.every((tab) => study.completed[tab]);
const hasModal = () => !!document.querySelector("dialog[open]");

function hints(selected) {
	for (const [i, item] of [...byId("guide").children].entries()) {
		item.classList.toggle("active", selected === i);
		item.lastChild.textContent = practice()
			? ["Try Poppy", "Check the jar", "Start fresh"][i]
			: ["Check the goal", "Visit a flower", "Use all 3 visits"][i];
	}
}
function teach() {
	const first = garden([]),
		after = garden(["poppy"]);
	const amount = after.meters[0].value;
	const dropText = amount === 1 ? "1 drop" : amount + " drops";
	byId("steps").textContent = practicePicked
		? "Practice · Look at the new amounts"
		: "Practice · Try a visit";
	byId("rule").textContent = practicePicked
		? index() === 0
			? "Poppy now gives one less. Daisy and Bluebell each give one more. Your honey stays in the jar."
			: "Poppy and Daisy traded their numbers. Next time Poppy gives 2 and Daisy gives 1. Your honey stays in the jar."
		: "Fill the jar in exactly 3 visits. First, try one practice visit. It won’t count.";
	byId("message").textContent = practicePicked
		? "You collected " + dropText + ". Here’s what each flower gives next."
		: "Pick Poppy to collect " + dropText + ".";
	for (const [i, button] of buttons.entries()) {
		button.disabled = practicePicked || i !== 0;
		button.classList.toggle("highlight", !practicePicked && i === 0);
		const id = flowers[i];
		const effect = byId(id + "-effect");
		const oldValue = Number(first.moves[id].match(/[0-9]+/)[0]);
		const newValue = Number(after.moves[id].match(/[0-9]+/)[0]);
		if (practicePicked) {
			effect.textContent = oldValue + " → " + newValue;
			effect.setAttribute(
				"aria-label",
				"Previously " + oldValue + ", now " + newValue,
			);
			button.classList.toggle("changed", oldValue !== newValue);
		} else {
			effect.removeAttribute("aria-label");
			effect.textContent = i === 0 ? "Take " + dropText : oldValue + " drops";
		}
	}
	hints(practicePicked ? 1 : 0);
	if (practicePicked) {
		next.hidden = false;
		next.textContent = "Start my 3 visits";
	}
}
function update() {
	const { history } = state();
	const meter = byId("meters").querySelector(".metric");
	if (!meter.querySelector(".jar"))
		meter.insertAdjacentHTML("afterbegin", data.jar);
	meter.querySelector(".jar").classList.toggle("empty", history.length === 0);
	const done = !practice() && history.length === 3;
	next.hidden = true;
	if (!practice()) {
		study.progress[study.tab] = history;
		if (done) study.completed[study.tab] ??= history;
	}
	for (const tab of labels) {
		const btn = byId("tab" + tab);
		btn.setAttribute("aria-pressed", String(tab === study.tab));
		btn.textContent = "Test " + tab + (study.completed[tab] ? " ✓" : "");
	}
	vote.disabled = !canVote();
	vote.textContent = study.vote ? "Results" : "Choose";
	const other = study.tab === "A" ? "B" : "A";
	byId("instruction").textContent = study.vote
		? "Open Results to see both makers’ notes."
		: canVote()
			? "You’ve played both. Which would you play again?"
			: study.completed[study.tab]
				? "Try Test " + other + " to compare."
				: study.completed[other]
					? "Finish this round to choose a favorite."
					: "Play one round of each, then choose your favorite.";
	buttons.forEach((b) => {
		b.disabled = false;
		b.classList.remove("changed", "highlight");
		b.querySelector(".effect").removeAttribute("aria-label");
	});
	byId("meters").classList.toggle("changed", practice() && practicePicked);
	if (practice()) teach();
	else {
		hints(-1);
		if (done) {
			next.textContent = study.vote
				? "See how they were made"
				: canVote()
					? "Choose a favorite"
					: "Play Test " + other;
			next.hidden = false;
		}
	}
	remember();
}
function openTab(tab) {
	study.tab = tab;
	practicePicked = false;
	reset();
	if (!practice()) for (const id of study.progress[tab]) act(id);
	update();
}
function restart() {
	practicePicked = false;
	reset();
	update();
}
function pick(id) {
	if (hasModal()) return;
	if (practice()) {
		if (practicePicked || id !== "poppy") return;
		practicePicked = true;
	}
	if (act(id)) {
		update();
		if (!next.hidden) next.focus({ preventScroll: true });
	}
}
buttons.forEach((button) => {
	button.onclick = () => pick(button.dataset.action);
});
document.addEventListener(
	"keydown",
	(e) => {
		if (e.ctrlKey || e.altKey || e.metaKey) return;
		if (hasModal()) {
			if (!byId("how").open || e.key !== "?") e.stopImmediatePropagation();
			return;
		}
		if (["1", "2", "3"].includes(e.key)) {
			e.stopImmediatePropagation();
			if (!e.repeat) pick(flowers[Number(e.key) - 1]);
		}
	},
	true,
);
byId("restart").onclick = byId("again").onclick = restart;
for (const tab of labels)
	byId("tab" + tab).onclick = () => {
		if (study.tab !== tab) openTab(tab);
	};
next.onclick = () => {
	if (practice()) {
		if (!practicePicked) return;
		study.practiced[study.tab] = true;
		restart();
		buttons[0].focus({ preventScroll: true });
	} else if (!canVote()) openTab(study.tab === "A" ? "B" : "A");
	else choose();
};

function receipt() {
	if (!study.vote) return;
	const picked =
		study.vote.choice === "tie"
			? "You picked no favorite."
			: "You chose Test " + study.vote.choice + ".";
	const msg = hosted
		? study.saved
			? "Saved on this server."
			: posting
				? "Saving on this server…"
				: persistent
					? "Saved on this device. Retrying automatically."
					: "Keep this tab open. Retrying automatically."
		: persistent
			? "Saved only on this device."
			: "Saved only in this tab.";
	byId("receipt").textContent = picked + " " + (refusal || msg);
	byId("fresh").disabled = hosted && !study.saved && !refusal;
}
async function deliver() {
	if (!hosted || refusal || posting || !study.vote || study.saved) return;
	clearTimeout(retryTimer);
	posting = true;
	receipt();
	const controller = new AbortController();
	const guard = setTimeout(() => controller.abort(), 5000);
	try {
		const response = await fetch("/ballots", {
			method: "POST",
			headers: { "Content-Type": "application/json", "X-FunAtlas-Vote": "1" },
			credentials: "omit",
			redirect: "error",
			signal: controller.signal,
			body: JSON.stringify({
				id: study.id,
				pair,
				a_slot: study.first + 1,
				plays: study.completed,
				...study.vote,
			}),
		});
		if (response.status === 409) {
			refusal =
				"Another tab already submitted a different vote. Your change was not counted.";
		} else if (response.status === 412) {
			refusal =
				"The server is showing a newer pair. Your vote stays here. Refresh to play the new version.";
		} else if (response.ok && (await response.json()).id === study.id) {
			study.saved = true;
			remember();
		}
	} catch {
		/* Restore the same vote on reconnection or reload. */
	} finally {
		posting = false;
		clearTimeout(guard);
		receipt();
		if (!study.saved && !refusal) retryTimer = setTimeout(deliver, 10000);
	}
}
function choose() {
	if (!canVote()) return;
	if (study.vote) {
		if (!byId("evidence").childElementCount) showEvidence();
		receipt();
		results.showModal();
		results.scrollTop = 0;
	} else ballot.showModal();
}
byId("consent").textContent = hosted
	? "Saving sends your choice, note, test order and first completed routes to this server. Leave out personal details."
	: "This file keeps your choice on this device. Nothing is sent.";
vote.onclick = choose;
byId("feedback").onsubmit = (e) => {
	e.preventDefault();
	if (!canVote() || study.vote) return;
	study.vote = {
		choice: new FormData(e.target).get("pick"),
		notes: byId("notes").value.trim(),
	};
	ballot.close();
	update();
	choose();
	deliver();
};
for (const close of document.querySelectorAll(".x"))
	close.onclick = () => close.closest("dialog").close();
byId("back").onclick = () => {
	results.close();
	restart();
};
byId("fresh").onclick = () => {
	if (hosted && !study.saved && !refusal) return;
	results.close();
	refusal = "";
	Object.assign(study, startComparison());
	byId("feedback").reset();
	byId("evidence").replaceChildren();
	openTab("A");
};
window.addEventListener("online", deliver);
openTab(study.tab);
deliver();
