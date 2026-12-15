(() => {
  "use strict";
  const game = window.Tide;
  const el = (id) => document.getElementById(id);
  const initial = new URLSearchParams(location.search).get("seed");
  const defaultSeed =
    /^\d{1,10}$/.test(initial) && Number(initial) <= 0xffffffff ? Number(initial) : 733;
  const slot = "tidepost.v1." + defaultSeed;
  const icon = (name, cls = "") =>
    `<svg class="${cls}" aria-hidden="true"><use href="#${name}"/></svg>`;
  const popup = el("popup");
  let state = game.create(defaultSeed);
  let commands = [];

  function issue(message) {
    el("problem").hidden = false;
    el("problem").textContent = message;
  }

  function persist() {
    try {
      sessionStorage.setItem(slot, JSON.stringify({ seed: state.seed, commands }));
    } catch {
      issue("Saving is disabled. Keep this tab open to finish the voyage.");
    }
  }

  function restore() {
    try {
      const raw = sessionStorage.getItem(slot);
      if (!raw) return;
      if (raw.length > 4096) throw new Error("Save is too large");
      const saved = JSON.parse(raw);
      state = game.replay(saved.seed, saved.commands);
      commands = saved.commands;
    } catch {
      issue("The saved voyage could not be read. You can start a fresh run here.");
    }
  }

  function start(seed) {
    state = game.create(seed);
    commands = [];
    if (popup.open) popup.close();
    persist();
    render();
  }

  function cardButton(key, i, draft) {
    const c = game.cards[key];
    const button = document.createElement("button");
    const blocked = !draft && !game.preview(state, i);
    button.type = "button";
    button.className = "card";
    button.dataset.card = key;
    button.dataset.action = (draft ? "take:" : "play:") + i;
    button.disabled = blocked;
    button.setAttribute(
      "aria-label",
      `${draft ? "Take" : "Play"} ${c.title}. ${c.cost} wind. ${c.text}`,
    );
    button.innerHTML =
      `<span class="illustration art-${c.art}"><svg viewBox="0 0 180 110" preserveAspectRatio="none" aria-hidden="true"><use href="#picture-${c.art}"/></svg></span>
       <span class="cost">${icon("wind")}${c.cost}</span>
       <span class="name">${c.title}</span>
       <span class="copy">${c.text}</span>` +
      (blocked ? '<span class="reason">Needs more wind</span>' : "");
    return button;
  }

  function render() {
    const { port, phase, miles, hand, offers } = state;
    const { title, goal } = game.ports[port];
    const draft = phase === "reward";
    const sailing = phase === "sail";
    const terminal = !draft && !sailing;
    const delivered = port + Number(draft || phase === "won");
    const playable = hand.some((_, i) => game.preview(state, i));
    const finalTurn = state.turn === game.turns;
    el("journey").textContent = `Delivery 0${port + 1} / 0${game.ports.length}`;
    el("port").textContent = title;
    el("miles").textContent = miles;
    el("goal").textContent = `of ${goal} miles`;
    el("track").max = goal;
    el("track").value = Math.min(miles, goal);
    document.querySelector(".ship").style.left = 47 + 25 * Math.min(miles / goal, 1) + "%";
    el("letters").setAttribute("aria-label", delivered + " letters delivered");
    el("letters").innerHTML = game.ports
      .map((_, i) => icon("post", i < delivered ? "" : "waiting"))
      .join("");
    el("wind-meter").innerHTML = Array.from({ length: game.wind }, (_, i) =>
      icon("wind", i < state.wind ? "" : "empty"),
    ).join("");
    el("wind-meter").setAttribute("aria-label", state.wind + " wind");
    el("light").textContent = state.light;
    el("turn").textContent = `${state.turn} / ${game.turns}`;
    el("end").disabled = !sailing;
    el("end").innerHTML =
      sailing && finalTurn ? "End leg" : 'End turn <span aria-hidden="true">→</span>';
    el("deck-count").textContent = state.deck.length;
    el("voyage").textContent = "Voyage No. " + state.seed;
    el("results").hidden = !terminal;
    el("cards").hidden = terminal || (sailing && !hand.length);
    el("cards").classList.toggle("reward", draft);
    const list = sailing ? hand : draft ? offers : [];
    el("cards").replaceChildren(...list.map((key, i) => cardButton(key, i, draft)));
    el("counts").textContent = sailing
      ? `Draw ${state.pile.length}  ·  Discard ${state.discard.length}`
      : `Delivered ${delivered} / ${game.ports.length}`;
    el("hints").textContent = terminal
      ? ""
      : draft
        ? "1 – 3   Choose card"
        : "1 – 4   Play card     /     E   End turn";
    if (sailing) {
      el("caption").textContent = "Your hand";
      const remaining = goal - miles;
      const target = `Sail ${remaining} more mile${remaining === 1 ? "" : "s"} ${finalTurn ? "this turn" : "by the end of turn " + game.turns}.`;
      el("instruction").textContent = !playable
        ? finalTurn
          ? "No playable cards remain. End the leg to see the result."
          : "No playable cards remain. End your turn to refill wind and draw a fresh hand."
        : target + " Wind refills each turn. Light lasts until you reach port.";
    } else if (draft) {
      el("caption").textContent = "Choose a delivery bonus";
      el("instruction").textContent =
        `Add one card to your deck before sailing to ${game.ports[port + 1].title}. Wind and light reset at port.`;
    } else {
      const won = phase === "won";
      el("caption").textContent = won ? "All letters delivered" : "The tide went out";
      el("instruction").textContent = won
        ? "Three harbors, three letters. The coast is quiet again."
        : `${goal - miles} miles short of ${title}. Your route ends here.`;
      el("ending").textContent = `${delivered} of ${game.ports.length} deliveries complete`;
    }
  }

  function dialog(title, body) {
    el("dialog-title").textContent = title;
    el("dialog-body").innerHTML = body;
    popup.showModal();
  }

  function act(command, confirmed = false) {
    if (
      !confirmed &&
      command === "end" &&
      state.phase === "sail" &&
      state.turn === game.turns &&
      state.hand.some((_, i) => game.preview(state, i))
    ) {
      dialog(
        "End this voyage?",
        '<p>You can still play cards. Ending the final turn before you reach port will end the voyage.</p><div class="actions"><button id="resume">Keep sailing</button><button id="confirm-end" class="primary">End voyage</button></div>',
      );
      el("resume").onclick = () => popup.close();
      el("confirm-end").onclick = () => {
        popup.close();
        act("end", true);
      };
      return;
    }
    const next = game.step(state, command);
    if (next === state) return;
    commands.push(command);
    state = next;
    persist();
    render();
  }

  function newSeed() {
    let seed = crypto.getRandomValues(new Uint32Array(1))[0];
    if (seed === state.seed) seed = (seed + 1) >>> 0;
    start(seed);
  }

  el("rules").onclick = () =>
    dialog(
      "How to play",
      `<p>Carry one letter to each of three harbors. Reach the indicated distance within three turns per harbor.</p>
      <ul>
        <li>Click or tap a card to play it. The number on the card is its wind cost.</li>
        <li>You have three wind each turn. A lit chart automatically spends one light for extra miles. Light carries between turns.</li>
        <li>End a turn to discard your hand and draw four. When the deck runs out, reshuffle the discard pile.</li>
        <li>Choose a bonus card after each of the first two deliveries. Each new leg starts with a fresh shuffle and no light.</li>
      </ul><p>Use 1–4 for the current cards and E to end your turn. Progress is saved in this tab when browser storage is available.</p>`,
    );
  el("deck").onclick = () => {
    const list = [...new Set(state.deck)].map(
      (k) =>
        `<li>${state.deck.filter((key) => key === k).length} × <strong>${game.cards[k].title}</strong> · ${game.cards[k].text}</li>`,
    );
    dialog(
      "Your deck",
      "<p>All cards in this voyage, including your hand and discards.</p><ul>" +
        list.join("") +
        "</ul>",
    );
  };
  el("new").onclick = () => {
    dialog(
      "Start over?",
      '<p>This will replace your current voyage. Replay with the same seed or draw a new one.</p><div class="actions"><button id="repeat">Replay voyage</button><button id="fresh" class="primary">New voyage</button></div>',
    );
    el("repeat").onclick = () => start(state.seed);
    el("fresh").onclick = newSeed;
  };
  el("again").onclick = () => start(state.seed);
  el("another").onclick = newSeed;
  document.addEventListener("click", (e) => {
    const button = e.target.closest("button[data-action]");
    if (!popup.open && button && !button.disabled) act(button.dataset.action);
  });
  document.addEventListener("keydown", (e) => {
    if (popup.open || e.ctrlKey || e.altKey || e.metaKey || e.repeat) return;
    if (e.key.toLowerCase() === "e") act("end");
    if (/^[1-4]$/.test(e.key))
      act((state.phase === "reward" ? "take:" : "play:") + (Number(e.key) - 1));
  });
  restore();
  render();
})();
