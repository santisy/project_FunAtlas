(() => {
  "use strict";
  const byId = id => document.getElementById(id);
  const payload = JSON.parse(byId("pair").textContent);
  byId("pair").remove();
  const letters = ["A", "B"];
  const key = "funatlas.wispwood." + payload.id;
  const labels = { A: "Test A", B: "Test B", tie: "Both equally", neither: "Neither" };
  const dialog = document.querySelector("dialog");
  const ballot = byId("ballot");
  const confirm = ballot.querySelector("button");
  const visited = new Set();
  const ready = new Set();
  let current = "A";
  let assignment = crypto.getRandomValues(new Uint8Array(1))[0] % 2;
  let vote = null;
  try {
    const saved = JSON.parse(sessionStorage.getItem(key));
    if (saved && [0, 1].includes(saved.assignment)) {
      assignment = saved.assignment;
      if (Object.hasOwn(labels, saved.vote?.choice)) vote = saved.vote;
    }
  } catch { /* Some browsers disallow storage for local files. */ }
  function remember() {
    try { sessionStorage.setItem(key, JSON.stringify({ assignment, vote })); }
    catch { /* The page works entirely in memory too. */ }
    if (vote) byId("open").querySelector("span").textContent = "View result";
  }
  remember();

  function build(letter) {
    return payload.games[letter === "A" ? assignment : 1 - assignment];
  }
  function select(letter, focus = false) {
    current = letter;
    for (const id of letters) {
      const on = id === letter;
      const button = byId("tab-" + id);
      button.setAttribute("aria-selected", String(on));
      button.tabIndex = on ? 0 : -1;
      byId("panel-" + id).inert = !on;
    }
    if (focus) byId("tab-" + letter).focus();
    if (ready.has(letter)) visited.add(letter);
    document.querySelector(".loading").hidden = ready.has(letter);
  }
  for (const letter of letters) {
    const tab = byId("tab-" + letter);
    tab.addEventListener("click", () => select(letter));
    tab.addEventListener("keydown", event => {
      if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) {
        event.preventDefault();
        const target = {Home: "A", End: "B"}[event.key] ?? (letter === "A" ? "B" : "A");
        select(target, true);
      }
    });
    const frame = byId("panel-" + letter).querySelector("iframe");
    frame.addEventListener("load", () => {
      ready.add(letter);
      if (current === letter) select(letter);
    }, {once: true});
    // Only local image paths change. Each sandbox keeps its own document alive.
    frame.srcdoc = build(letter).html.replace(/assets\/(?:cards|scene|hero)\.png/g, name => payload.art[name]);
  }

  function renderDialog() {
    const first = !vote && visited.size !== 2;
    byId("first").hidden = !first;
    ballot.hidden = first || !!vote;
    byId("result").hidden = !vote;
    if (first) {
      byId("heading").textContent = "Try both games first";
      byId("explain").textContent = "Switch with the tabs at the top. You can come back to the same hand in either game.";
      byId("try-other").textContent = "Play Test " + (current === "A" ? "B" : "A");
    } else if (!vote) {
      byId("heading").textContent = "Which game would you play again?";
      byId("explain").textContent = "Confirm your choice to see which build used FunAtlas. You can keep playing both afterward.";
    } else {
      byId("heading").textContent = "The two builds";
      byId("explain").textContent = "You chose “" + labels[vote.choice] + "”. Both started with the same brief, art, model and time limit.";
      const rows = letters.map(letter => {
        const row = document.createElement("div");
        const title = document.createElement("strong");
        title.textContent = labels[letter];
        row.append(title, build(letter).used ? "Codex with FunAtlas" : "Codex alone");
        return row;
      });
      byId("mapping").replaceChildren(...rows);
      const count = payload.games.find(game => game.used).successes;
      byId("details").textContent = `One builder made ${count} successful FunAtlas calls. This is one pair of independently designed games. A vote measures your preference for these two builds.`;
    }
  }
  byId("open").addEventListener("click", () => {
    renderDialog();
    dialog.showModal();
  });
  byId("close").addEventListener("click", () => dialog.close());
  byId("try-other").addEventListener("click", () => {
    dialog.close();
    select(current === "A" ? "B" : "A", true);
  });
  dialog.addEventListener("click", event => {
    if (event.target !== dialog) return;
    const r = dialog.getBoundingClientRect();
    if (event.clientX < r.left || event.clientX > r.right || event.clientY < r.top || event.clientY > r.bottom)
      dialog.close();
  });
  ballot.addEventListener("change", () => { confirm.disabled = !ballot.elements.choice.value; });
  ballot.addEventListener("submit", event => {
    event.preventDefault();
    if (vote || visited.size < 2 || !ballot.elements.choice.value) return;
    vote = { choice: ballot.elements.choice.value, notes: byId("notes").value.trim() };
    remember();
    renderDialog();
    byId("download").focus();
  });
  byId("download").addEventListener("click", () => {
    if (!vote) return;
    const data = { experiment: "FunAtlas Wispwood", pair: payload.id, initialSeed: 733,
      choice: labels[vote.choice], notes: vote.notes, builds: {} };
    for (const letter of letters) {
      const { sha256, used, successes } = build(letter);
      data.builds[letter] = { sha256, funatlas: used, successfulCalls: successes };
    }
    const link = document.createElement("a");
    link.download = "FunAtlas-Wispwood-result.json";
    link.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], {type:"application/json"}));
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 5000);
  });
})();
