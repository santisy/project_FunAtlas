/* One renderer for human play, maker previews and the independent browser. */
"use strict";
const SkyPost = (() => {
  const $ = id => document.getElementById(id);
  const element = (tag, text = "", style = "") => {
    const node = document.createElement(tag);
    node.textContent = text;
    if (style) node.className = style;
    return node;
  };
  const word = (km, fuel) => km + " km, " + (fuel === 0 ? "keep fuel" :
    (fuel > 0 ? "gain " : "spend ") + Math.abs(fuel) + " fuel");
  const table = deck => (seed, path) => {
    const state = deck.skies[seed][path];
    return {km: state.km, fuel: state.fuel, tip: deck.tips[state.tip],
      cards: state.cards.map(i => deck.cards[i])};
  };

  function position(read, seed, path) {
    const {km, fuel, tip, cards} = read(seed, path);
    const left = 5 - path.length + Number(path.length > 2);
    const phase = !left ? (km >= 22 ? "won" : "lost") : path.length === 2 ? "reward" : "play";
    const hand = cards.map(({name, art, note}, index) => {
      const next = read(seed, path + index);
      const distance = next.km - km, change = next.fuel - fuel;
      const action = phase === "reward" ? "Add " + name + " for the next three flights" :
        name + ". Fly " + word(distance, change) + ". Reach " + next.km + " km with " + next.fuel + " fuel";
      return {name, art, note, distance, change, label: action + ". " + note};
    });
    const summary = "Reach 22 km in five flights. " + km + " km flown, " + fuel +
      " fuel, " + left + " flights left. " +
      (phase === "reward" ? "Pick a card to keep for your last three flights. " : "") + tip;
    return {seed, path, phase, stage: 1, turn: path.length + 1, km, fuel, left, tip, summary,
      hand, actions: hand.map((_, i) => "pick" + (i + 1))};
  }

  function cardFace(card, i, reward) {
    const button = element("button", "", "card");
    const picture = element("span", "", "picture");
    picture.style.setProperty("--art-x", (card.art % 3 * 50) + "%");
    picture.style.setProperty("--art-y", card.art >= 3 ? "100%" : "0%");
    picture.append(element("kbd", i + 1));
    const changes = element("span", "", "changes");
    if (reward) {
      changes.append(element("strong", "Add to hand", "add"));
    } else {
      const d = element("strong", "+" + card.distance);
      d.append(element("span", "km"));
      const f = element("strong", card.change > 0 ? "+" + card.change :
        card.change < 0 ? "−" + -card.change : "0",
        card.change < 0 ? "cost" : card.change === 0 ? "same" : "");
      f.append(element("span", "fuel"));
      changes.append(d, f);
    }
    button.append(picture, element("strong", card.name, "name"), changes,
      element("span", card.note, "note"));
    button.setAttribute("aria-label", card.label);
    return button;
  }

  let current, hooks;
  function prompt(title, body) {
    $("headline").textContent = title;
    $("tip").textContent = body;
  }
  function guide(state) {
    const selected = state.hand[current.demo];
    const adding = state.phase === "reward";
    if (current.guide === 1) {
      prompt("Deliver the letter", adding ?
        "You have three flights left. Add a card for free without using a flight." :
        "Reach 22 km in five flights. Faster cards can cost fuel. Watch the three counters.");
    } else if (current.guide === 2) {
      prompt("Try a card", adding ? "Tap a card to preview adding it to your hand. This is practice." :
        "Tap any card for a free preview. Green adds distance or fuel. Orange spends fuel.");
    } else {
      const effect = adding ? " would appear in your last three hands." :
        " would put you at " + (state.km + selected.distance) + " km with " +
        (state.fuel + selected.change) + " fuel.";
      prompt("Ready to fly?", selected.name + effect + (state.path === "" ?
        " Add a card after flight two." : " No move spent."));
    }
    document.querySelectorAll(".guide i").forEach((el, i) =>
      el.classList.toggle("current", i === current.guide - 1));
    $("back").hidden = current.guide < 2;
    $("next").hidden = current.guide === 2;
    $("next").textContent = current.guide === 1 ? "Next  →" :
      current.path ? "Back to game" : "Start flying";
  }

  function draw({travel = false} = {}) {
    const path = current.guide ? current.example : current.path;
    const at = p => position(current.read, current.seed, p);
    const state = at(path);
    const final = !state.left, reward = state.phase === "reward";
    const guided = current.guide > 0;
    const remaining = Math.max(0, 22 - state.km);
    const progress = Math.min(1, state.km / 22);
    const last = path ? at(path.slice(0, -1)).hand[+path.at(-1)] : null;
    document.body.classList.toggle("guided", guided);
    document.body.classList.toggle("reward", reward);
    document.body.classList.toggle("finished", final);
    document.body.dataset.guide = current.guide;
    $("help").setAttribute("aria-pressed", String(guided));
    document.querySelectorAll(".guide").forEach(el => { el.hidden = !guided; });
    $("manifest").classList.toggle("pulse", travel);
    $("craft").classList.toggle("flying", travel);
    $("craft").parentNode.style.setProperty("--craft-x", (18 + progress * 49) + "%");
    $("craft").style.setProperty("--craft-y", (44 - 8 * Math.sin(progress * 2 * Math.PI)) + "%");
    $("km").textContent = state.km;
    $("fuel").textContent = state.fuel;
    $("left").textContent = state.left;
    $("toGo").textContent = remaining ? remaining + " km to go" : "Delivered!";
    $("distance").style.width = (progress * 100) + "%";
    for (const [id, count, active] of [["flights", 5, state.left], ["tank", 9, state.fuel]]) {
      $(id).replaceChildren(...Array.from({length: count}, (_, i) => element("i", "", i < active ? "on" : "")));
    }
    $("last").hidden = !last;
    if (last) {
      const fuel = last.change ? " · " + (last.change > 0 ? "+" : "−") +
        Math.abs(last.change) + " fuel" : "";
      $("last").textContent = path.length === 3 ? last.name + " added" :
        last.name + " · +" + last.distance + " km" + fuel;
    }
    $("hand").hidden = final;
    $("result").hidden = !final;
    $("hand").replaceChildren();
    if (guided) {
      guide(state);
    } else if (final) {
      $("outcome").textContent = remaining ? remaining + " km short" : "Mail delivered!";
      $("reason").textContent = "You flew " + state.km + " km in five flights. " +
        (remaining ? "The post office is 22 km away." :
          "Your letter reached the post office with " + state.fuel + " fuel left.");
      $("seal").textContent = remaining ? "DELAYED" : "ARRIVED";
      $("continue").textContent = hooks.finishLabel?.() || "";
      $("continue").hidden = !hooks.finish;
    } else {
      prompt(reward ? "Keep one for three flights" : state.left === 1 ? "Choose your last flight" :
        "Choose a flight", state.tip);
    }
    for (const [i, card] of state.hand.entries()) {
      const button = cardFace(card, i, reward);
      if (!guided) button.dataset.action = state.actions[i];
      if (current.guide === 1) button.disabled = true;
      if (current.guide === 3 && current.demo === i) button.classList.add("demo");
      button.addEventListener("click", event => {
        if (guided) {
          current.demo = i;
          current.guide = 3;
          draw();
          if (!event.detail) $("next").focus({preventScroll: true});
        } else {
          play(state.actions[i]);
          if (!event.detail) {
            const following = $("hand").children[i] || $("hand").firstElementChild || $("repeat");
            following.focus({preventScroll: true});
          }
        }
      });
      $("hand").append(button);
    }
    $("footline").textContent = guided ? (hooks.finish ?
      "Practice only · Play A and B, then vote" : "Practice only · No moves spent") : final ? "" :
      reward ? "Pick one for the last three flights. This costs no fuel or flight." :
      path.length < 2 ? "One card per flight · Add a card after flight two" :
      "Tap one card to fly · Reach 22 km by the end";
    hooks.change?.(current);
  }

  function play(id) {
    if (current.guide) return false;
    const i = position(current.read, current.seed, current.path).actions.indexOf(id);
    if (i < 0) return false;
    current.path += i;
    draw({travel: true});
    return true;
  }
  function teach() {
    current.guide = 1;
    current.demo = 0;
    current.example = current.path.length === 6 ? "" : current.path;
    draw();
  }
  function resume() {
    current.guide = 0;
    current.learned = true;
    draw();
  }
  function reset(seed = current.seed) {
    if (![733, 1991].includes(seed)) return false;
    current.seed = seed;
    current.path = "";
    if (!current.learned) teach();
    else resume();
    return true;
  }
  function set(active, actions = {}) {
    current = active;
    hooks = actions;
    if (!current.learned && !current.guide) teach();
    else draw();
  }
  function game(read, seed = 733, learned = false) {
    return {read, path: "", guide: 0, learned, seed, example: "", demo: 0};
  }
  $("manifest").addEventListener("animationend", () => $("manifest").classList.remove("pulse"));
  $("back").onclick = () => {
    current.guide = Math.max(1, current.guide - 1);
    draw();
  };
  $("next").onclick = () => {
    if (current.guide === 3) resume();
    else { current.guide = 2; draw(); }
  };
  $("restart").onclick = $("repeat").onclick = () => reset();
  $("continue").onclick = () => hooks.finish?.();
  $("help").onclick = () => current.guide && current.learned ? resume() : teach();
  document.addEventListener("keydown", event => {
    if ($("modal").open || event.repeat || event.ctrlKey || event.altKey || event.metaKey) return;
    if (event.key === "Escape" && current.learned && current.guide) resume();
    if (/^[1-3]$/.test(event.key)) $("hand").children[Number(event.key) - 1]?.click();
  });
  window.gameQA = {state: () => position(current.read, current.seed, current.path), act: play, reset};
  return {game, set, table, position, element, $};
})();
