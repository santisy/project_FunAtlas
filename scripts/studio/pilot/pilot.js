(() => {
  "use strict";
  const game = window.Tide;
  const pair = window.Pair;
  const build = "@BUILD@";
  const slot = "funatlas.tidepost.preview.1";
  const served = location.protocol === "http:" || location.protocol === "https:";
  const el = (id) => document.getElementById(id);
  const screen = el("screen");
  const popup = el("popup");
  const icon = (name, cls = "") => `<svg class="${cls}" aria-hidden="true"><use href="#${name}"/></svg>`;
  const art = (key) => {
    const c = game.cards[key];
    return `<span class="illustration art-${c.art}"><svg viewBox="0 0 180 110" preserveAspectRatio="none" aria-hidden="true"><use href="#picture-${c.art}"/></svg></span>`;
  };
  let session = null;

  function notice(message) {
    el("problem").hidden = false;
    el("problem").textContent = message;
  }

  function persist() {
    try {
      if (session) sessionStorage.setItem(slot, JSON.stringify(pair.record(session, build)));
      else sessionStorage.removeItem(slot);
    } catch {
      notice("Keep this tab open. This browser has disabled session saving.");
    }
  }

  function restore() {
    try {
      const raw = sessionStorage.getItem(slot);
      if (raw === null) return;
      if (raw.length > 4096) throw new Error("Invalid save");
      session = pair.replay(JSON.parse(raw), build);
    } catch {
      session = null;
      notice("The saved pair is unavailable or belongs to an older build. Start a new pair here.");
    }
  }

  const rules = `<p>Deliver a letter to each of three harbors. Reach the distance shown within three turns per harbor.</p>
    <ul><li>Play a card by tapping it. Pay its wind cost and sail the miles shown. Each turn starts with three wind.</li>
    <li>Beacons and jars store light. A chart spends one light automatically for extra miles. Light lasts until the next harbor.</li>
    <li>Once per delivery, you can swap one card from a full hand before playing on turn one or two. This costs no wind. The discarded card can return after a reshuffle.</li>
    <li>End a turn to discard the remaining hand and draw four. When the pile runs out, discards are shuffled back in.</li>
    <li>Pick one bonus card at each of the first two harbors. A missed delivery ends the voyage. Both endings count.</li></ul>
    <p>Keyboard shortcuts are 1–4 for cards, S for swap and E for end turn. Press Escape to close a dialog.</p>`;

  function welcome() {
    return `<div class="cover">
      <div class="view postcard">
        <div class="weather"></div>
        <svg class="ship" viewBox="0 0 150 140" aria-hidden="true"><use href="#boat"/></svg>
        <div class="destination">
          <div class="caps eyebrow">A coastal card game</div>
          <h1 tabindex="-1">Tidepost</h1>
          <p>Three letters. A changing tide.<br>Can you reach the last harbor?</p>
        </div>
      </div>
      <div class="docket">
        <div class="caps"><span class="stamp">Playtest 01</span> Rule comparison</div>
        <h2>One route, two voyages</h2>
        <p>Play both versions in a random order, then pick your favorite or call it a tie. The same starting deck and route carry over. The rule change is revealed after your choice.</p>
        <div class="actions">
          <button class="primary" id="start" data-cmd="start">Start blind playtest <span aria-hidden="true">→</span></button>
          ${served ? '<a href="Tidepost.html" class="as-button">Play solo</a>' : '<button data-cmd="rules">Learn the rules</button>'}
        </div>
        <div class="fan" aria-hidden="true">
          ${["glow", "sail", "chart"].map((k) => `<div>${art(k)}<b>${game.cards[k].title}</b></div>`).join("")}
        </div>
      </div></div>
      <div class="fine"><span>${icon("post")} Private session · No uploads</span>
      <span>Answers stay in this tab. Download a copy after voting.</span></div>`;
  }

  function card(key, i, draft) {
    const c = game.cards[key];
    const blocked = !draft && !game.preview(session.game, i);
    return `<button class="card" data-card="${key}" data-action="${draft ? "take" : "play"}:${i}"
       aria-label="${draft ? "Take" : "Play"} ${c.title}. ${c.cost} wind. ${c.text}" ${blocked ? "disabled" : ""}>
       ${art(key)}<span class="cost">${icon("wind")}${c.cost}</span>
       <span class="name">${c.title}</span><span class="copy">${c.text}</span>
       ${blocked ? '<span class="reason">Needs more wind</span>' : ""}</button>`;
  }

  function incoming() {
    const key = pair.nextCard(session);
    const c = game.cards[key];
    return `<div class="incoming">
      ${key ? art(key) : `<span class="back">${icon("crest")}</span>`}
      <div><strong>${c ? "Next · " + c.title + " · " + c.cost + " wind" : "Next · Face down"}</strong>
      <span>${c ? c.text : "Swap to reveal the top card."}</span></div></div>`;
  }

  function swap() {
    const g = session.game;
    if (pair.available(session)) {
      return `<div class="swap-box">${incoming()}<button id="swap" data-cmd="swap">Swap a card</button></div>`;
    }
    if (session.history.at(-1)?.startsWith("swap:")) {
      const action = session.history.at(-1);
      return `<p class="swapped" role="status">${icon("deck-icon")} Drew ${game.cards[g.hand[Number(action.at(-1))]].title}. Swap used for this delivery.</p>`;
    }
    return "";
  }

  function play() {
    const g = session.game;
    const { title, goal } = game.ports[g.port];
    const draft = g.phase === "reward";
    const finalTurn = g.turn === game.turns;
    const playable = g.hand.some((_, i) => game.preview(g, i));
    const left = goal - g.miles;
    const hint = draft
      ? "Choose one bonus to add before sailing to " + game.ports[g.port + 1].title + "."
      : !playable
        ? finalTurn
          ? "No playable cards remain. End the leg to see the result."
          : "No playable cards remain. End your turn to draw four and refill wind."
        : `Sail ${left} more mile${left === 1 ? "" : "s"} ${finalTurn ? "this turn" : "by the end of turn 3"}.` +
          (pair.available(session)
            ? " Swap once per delivery, before playing on turn 1 or 2."
            : " Wind refills each turn. Light lasts until port.");
    const cards = draft ? g.offers : g.hand;
    return `<section class="view" aria-label="Voyage progress">
      <div class="weather"></div>
      <svg class="ship" viewBox="0 0 150 140" aria-hidden="true"><use href="#boat"/></svg>
      <div class="destination">
        <div id="journey" class="caps">Voyage ${session.index + 1} of 2 · Leg ${g.port + 1} of 3</div>
        <h1 id="port" tabindex="-1">${title}</h1>
        <div class="distance"><strong id="miles">${g.miles}</strong><span id="goal">of ${goal} miles</span></div>
        <progress id="track" aria-label="Miles sailed" value="${Math.min(g.miles, goal)}" max="${goal}"></progress>
      </div>
      <div class="letters" aria-label="${g.port + Number(draft)} letters delivered">${game.ports.map((_, i) => icon("post", i < g.port + Number(draft) ? "" : "waiting")).join("")}</div>
    </section>
    <section class="dashboard" aria-label="Current turn">
      <div class="stat"><span class="caps">Turn</span><strong id="turn">${g.turn} / ${game.turns}</strong></div>
      <div class="stat"><span class="caps">Wind</span><div id="wind-meter" class="meter" aria-label="${g.wind} wind">${Array.from({ length: game.wind }, (_, i) => icon("wind", i < g.wind ? "" : "empty")).join("")}</div></div>
      <div class="stat"><span class="caps">Light</span><div class="light">${icon("sun")}<strong id="light">${g.light}</strong></div></div>
      <button class="primary" id="end" data-action="end" ${draft ? "disabled" : ""}>${finalTurn ? "End leg" : 'End turn <span aria-hidden="true">→</span>'}</button>
    </section>
    <section class="table" aria-labelledby="caption">
      <div class="rail"><h2 id="caption">${draft ? "Delivery complete · Choose a bonus" : "Your hand"}</h2>
        <div id="counts">${draft ? "Bonus " + (g.port + 1) + " of 2" : "Draw " + g.pile.length + " · Discard " + g.discard.length}</div></div>
      <p id="instruction" role="status">${hint}</p>
      ${draft ? "" : swap()}
      <div id="cards" class="hand${draft ? " reward" : ""}" ${cards.length ? "" : "hidden"}>${cards.map((k, i) => card(k, i, draft)).join("")}</div>
    </section>
    <footer><span>Tidepost · Voyage ${session.index + 1}/2</span><span id="hints">${draft ? "1–3 Choose card" : "1–4 Play card · S Swap · E End turn"}</span></footer>`;
  }

  function sheet(tag, title, body) {
    return `<article class="sheet">
      <div class="view banner"><div class="weather"></div><div class="destination">
        <span class="caps eyebrow">${tag}</span><h1 tabindex="-1">${title}</h1></div></div>
      <div class="survey">${body}</div></article>`;
  }

  function scale(key, prompt, low, high) {
    return `<fieldset><legend>${prompt}</legend>
      <div class="scale">${[1, 2, 3, 4, 5].map((n) => `<label><input type="radio" name="${key}" value="${n}"><span>${n}</span></label>`).join("")}</div>
      <div class="ends"><span>${low}</span><span>${high}</span></div>
      <label class="skip"><input type="radio" name="${key}" value="0" checked> No rating</label>
      </fieldset>`;
  }

  function rate() {
    const g = session.game;
    const goal = game.ports[g.port];
    const won = g.phase === "won";
    const result = won
      ? "All three letters arrived."
      : `${g.port} of 3 letters delivered. You finished ${goal.goal - g.miles} mile${goal.goal - g.miles === 1 ? "" : "s"} short of ${goal.title}.`;
    return sheet(
      "Voyage " + (session.index + 1) + " of 2",
      won ? "Safe in port" : "The tide went out",
      `<p class="lead">${result} Both ratings are optional.</p>
      <form id="rate">
      ${scale("agency", "How much control did you feel over your hand?", "None", "A great deal")}
      ${scale("enjoyment", "How much did you enjoy this voyage?", "Not at all", "Very much")}
      <button class="primary" id="continue">${session.index === 0 ? "Save and continue" : "Compare voyages"} <span aria-hidden="true">→</span></button></form>`,
    );
  }

  function ready() {
    return sheet(
      "Halfway there",
      "Second voyage",
      `<h2>Same coast, fresh start</h2>
      <p>The first voyage is saved. This voyage uses the same starting seed. Your choices can lead to a different hand later.</p>
      <button class="primary" id="begin" data-action="begin">Set sail <span aria-hidden="true">→</span></button>`,
    );
  }

  const labels = {
    first: "First voyage",
    second: "Second voyage",
    tie: "Both equally",
    unsure: "No opinion",
  };
  function vote() {
    return sheet(
      "Both voyages complete",
      "Your choice",
      `<form id="ballot"><fieldset><legend>Which version would you play again?</legend>
       <div class="choices">${Object.entries(labels)
         .map(
           ([k, v]) =>
             `<label><input type="radio" required name="preference" value="${k}"><span>${v}</span></label>`,
         )
         .join("")}</div></fieldset>
       <p>The next screen reveals the difference. Your answers stay in this tab unless you download a copy.</p>
       <button class="primary" id="reveal">Save choice &amp; reveal</button></form>`,
    );
  }

  const finish = `<div class="actions"><button class="primary" data-cmd="download" id="download">Download record</button>
    <button data-cmd="clear" id="reset">Clear &amp; start over</button></div>
    <p class="footnote">The JSON record contains this pair’s seed, rules, game actions and answers. It contains no name or account ID.</p>`;

  function revealed() {
    const summary = pair.report(session, build);
    return sheet(
      "Rule comparison · Results",
      "Under the cards",
      `<h2>Your pick · ${labels[session.choice]}</h2>
      <p>Both voyages allowed one swap per delivery. In one, you saw the next card before committing. In the other, it stayed face down until you swapped.</p>
      <div class="records">${summary.runs
        .map(
          (r, i) => `<section><span class="caps">${labels[i === 0 ? "first" : "second"]}</span>
        <h3>${r.rule === "visible" ? "Preview shown" : "Face down"}</h3>
        <dl><dt>Control</dt><dd>${r.rating.agency || "—"}</dd><dt>Enjoyment</dt><dd>${r.rating.enjoyment || "—"}</dd>
        <dt>Swaps used</dt><dd>${r.swaps}</dd><dt>Deliveries</dt><dd>${r.rating.deliveries} / 3</dd></dl></section>`,
        )
        .join("")}</div>
      <p class="footnote">Ratings use a 1–5 scale. A dash means no rating. This pair compares two rules. Both versions use the same game code. Order and familiarity can affect a preference.</p>
      ${finish}`,
    );
  }

  function stopped() {
    return sheet(
      "Incomplete · Excluded",
      "Playtest closed",
      `<h2>This pair has no vote</h2><p>You can keep a local copy of the actions that led here. A technical issue should be checked before any further comparison.</p>${finish}`,
    );
  }

  function dialog(title, body) {
    el("dialog-title").textContent = title;
    el("dialog-body").innerHTML = body;
    if (!popup.open) popup.showModal();
  }

  function showDeck() {
    const deck = session.game.deck;
    const list = [...new Set(deck)]
      .map(
        (k) =>
          `<li>${deck.filter((x) => x === k).length} × <b>${game.cards[k].title}</b> · ${game.cards[k].text}</li>`,
      )
      .join("");
    dialog(
      "Your deck",
      `<p>All ${deck.length} cards, including discards and your current hand.</p><ul>${list}</ul>`,
    );
  }

  function chooseSwap() {
    if (!pair.available(session)) return;
    dialog(
      "Choose a card to discard",
      `${incoming()}<p>This uses your one swap for this delivery. You keep all three wind.</p>
       <div class="swap-choices">${session.game.hand.map((key, i) => `<button data-swap="${i}">${art(key)}<span>Discard ${game.cards[key].title}</span></button>`).join("")}</div>
       <button data-cmd="cancel" id="cancel">Keep my hand</button>`,
    );
  }

  function confirmStop() {
    dialog(
      "Leave this playtest?",
      `<p>Choose a problem to record, or leave without a reason. This pair will have no vote.</p>
       <div class="exits">${[
         ["controls", "Controls"],
         ["display", "Display"],
         ["rules", "Game rules"],
         ["other", "Other problem"],
         ["leave", "Leave without a reason"],
       ]
         .map(([k, v]) => `<button data-exit="${k}">${v}</button>`)
         .join("")}</div><button class="primary" data-cmd="cancel">Keep playing</button>`,
    );
  }

  function download() {
    const summary = pair.report(session, build);
    const a = document.createElement("a");
    const href = URL.createObjectURL(
      new Blob([JSON.stringify(summary, null, 2) + "\n"], { type: "application/json" }),
    );
    a.href = href;
    a.download = "Tidepost-" + session.seed + "-" + summary.result + ".json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(href), 30000);
  }

  function render(previous = null, action = "") {
    const phase = session?.phase || "welcome";
    const active = ["play", "rate", "ready", "vote"].includes(phase);
    el("stop").hidden = !active;
    el("guide").hidden = active || !served;
    el("deck").hidden = phase !== "play";
    if (phase === "play") el("deck").textContent = "Deck " + session.game.deck.length;
    const content = { welcome, play, rate, ready, vote, stopped, revealed };
    screen.innerHTML = content[phase]();
    screen.className = "phase-" + phase;
    const headline = screen.querySelector("h1");
    document.title = headline.textContent + " · FunAtlas";
    if (phase === "play") {
      const g = session.game;
      const distance = Math.min(g.miles / game.ports[g.port].goal, 1);
      screen.querySelector(".ship").style.left = 47 + distance * 25 + "%";
    }
    if (
      !previous ||
      previous.phase !== phase ||
      (phase === "play" &&
        (session.game.port !== previous.game.port || previous.game.phase !== session.game.phase))
    ) {
      window.scrollTo(0, 0);
      if (previous) headline.focus({ preventScroll: true });
    } else if (phase === "play") {
      const current = action.startsWith("swap:") ? "play:" + action.at(-1) : action;
      const target =
        Array.from(screen.querySelectorAll(".card:enabled")).find((b) => b.dataset.action === current) ||
        screen.querySelector(".card:enabled") ||
        el("end");
      target.focus({ preventScroll: true });
      if (target.getBoundingClientRect().bottom > innerHeight || target.getBoundingClientRect().top < 0)
        target.scrollIntoView({ block: "nearest" });
    }
  }

  function act(action, confirmed = false) {
    if (!session) return;
    const g = session.game;
    if (
      !confirmed &&
      action === "end" &&
      session.phase === "play" &&
      g.phase === "sail" &&
      g.hand.some((_, i) => game.preview(g, i)) &&
      (g.turn === game.turns || g.wind === game.wind)
    ) {
      const last = g.turn === game.turns;
      dialog(
        last ? "End this voyage?" : "End this turn?",
        `<p>${last ? "You still have playable cards. Ending the final turn now will end the voyage." : "You have all three wind left. Your remaining cards will be discarded."}</p>
         <div class="actions"><button data-cmd="cancel">Keep sailing</button><button class="primary" data-cmd="end-now" id="confirm-end">${last ? "End voyage" : "End turn"}</button></div>`,
      );
      return;
    }
    const next = pair.step(session, action);
    if (next === session) return;
    const previous = session;
    session = next;
    persist();
    render(previous, action);
  }

  function command(key) {
    switch (key) {
      case "rules":
        dialog("How to play", rules);
        break;
      case "deck":
        showDeck();
        break;
      case "swap":
        chooseSwap();
        break;
      case "stop":
        confirmStop();
        break;
      case "end-now":
        act("end", true);
        break;
      case "download":
        download();
        break;
      case "clear":
        dialog(
          "Clear this pair?",
          '<p>Download a record first if you want to keep it. Starting over clears both voyages in this tab.</p><div class="actions"><button data-cmd="cancel">Go back</button><button class="primary" data-cmd="erase">Clear pair</button></div>',
        );
        break;
      case "erase":
        session = null;
        persist();
        render();
        el("start").focus({ preventScroll: true });
        break;
      case "start": {
        if (session) return;
        const [seed, bit] = crypto.getRandomValues(new Uint32Array(2));
        session = pair.create(seed, bit % 2 === 0 ? "concealed" : "visible");
        persist();
        render();
        screen.querySelector("h1").focus({ preventScroll: true });
        break;
      }
    }
  }

  document.addEventListener("click", (event) => {
    const button = event.target.closest("button");
    if (!button || button.disabled) return;
    const { action, cmd, swap, exit } = button.dataset;
    if (popup.open && !popup.contains(button)) return;
    if (popup.open && (cmd || swap !== undefined || exit)) popup.close();
    if (action) act(action);
    if (swap !== undefined) act("swap:" + swap);
    if (exit) act("exit:" + exit);
    if (cmd) command(cmd);
  });

  screen.addEventListener("submit", (event) => {
    event.preventDefault();
    const data = new FormData(event.target);
    if (event.target.id === "rate") act(`rate:${data.get("agency")}:${data.get("enjoyment")}`);
    if (event.target.id === "ballot") act("vote:" + data.get("preference"));
  });

  document.addEventListener("keydown", (e) => {
    if (
      !session ||
      session.phase !== "play" ||
      popup.open ||
      e.ctrlKey ||
      e.altKey ||
      e.metaKey ||
      e.repeat
    )
      return;
    if (e.key.toLowerCase() === "e") act("end");
    if (e.key.toLowerCase() === "s") chooseSwap();
    if (/^[1-4]$/.test(e.key))
      act((session.game.phase === "reward" ? "take:" : "play:") + (Number(e.key) - 1));
  });
  restore();
  render();
})();
