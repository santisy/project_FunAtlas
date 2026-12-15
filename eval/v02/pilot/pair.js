/* One rule experiment. Counterpart runs differ only in the visibility of the next card. */
((root) => {
  "use strict";
  const game = root.Tide || require("../starter/tide.js");
  const names = ["concealed", "visible"];
  const preferences = ["first", "second", "tie", "unsure"];
  const reasons = ["controls", "display", "rules", "other", "leave"];

  function check(value) {
    if (!value) throw new Error("Invalid playtest record");
  }

  function create(seed, first) {
    check(names.includes(first));
    return {
      seed,
      order: [first, names[1 - names.indexOf(first)]],
      phase: "play",
      index: 0,
      game: game.create(seed),
      spent: false,
      history: [],
      ratings: [],
      choice: null,
      reason: null,
    };
  }

  function available(s) {
    const g = s.game;
    return (
      s.phase === "play" &&
      g.phase === "sail" &&
      !s.spent &&
      g.turn <= 2 &&
      g.hand.length === game.handSize &&
      g.pile.length > 0
    );
  }

  function nextCard(s) {
    return available(s) && s.order[s.index] === "visible" ? s.game.pile.at(-1) : null;
  }

  function play(s, action) {
    const previous = s.game;
    let spent = s.spent;
    let next;
    if (/^swap:[0-3]$/.test(action)) {
      if (!available(s)) return s;
      next = structuredClone(previous);
      const slot = Number(action.at(-1));
      next.discard.push(next.hand[slot]);
      next.hand[slot] = next.pile.pop();
      spent = true;
    } else {
      if (!/^(end|take:[0-2]|play:[0-3])$/.test(action)) return s;
      next = game.step(previous, action);
      if (next === previous) return s;
      if (next.port !== previous.port) spent = false;
    }
    const done = next.phase === "lost" || next.phase === "won";
    return { ...s, game: next, spent, phase: done ? "rate" : "play" };
  }

  function transition(s, action) {
    if (typeof action !== "string" || ["revealed", "stopped"].includes(s.phase)) return s;
    if (action.startsWith("exit:") && reasons.includes(action.slice(5))) {
      return { ...s, phase: "stopped", reason: action.slice(5) };
    }
    if (s.phase === "play") return play(s, action);
    if (s.phase === "rate" && /^rate:[0-5]:[0-5]$/.test(action)) {
      const [, agency, enjoyment] = action.split(":");
      const ratings = [
        ...s.ratings,
        {
          agency: Number(agency) || null,
          enjoyment: Number(enjoyment) || null,
          outcome: s.game.phase,
          deliveries: s.game.port + Number(s.game.phase === "won"),
        },
      ];
      if (s.index === 1) return { ...s, ratings, phase: "vote" };
      return { ...s, index: 1, ratings, phase: "ready" };
    }
    if (s.phase === "ready" && action === "begin") {
      return { ...s, phase: "play", spent: false, game: game.create(s.seed) };
    }
    if (s.phase === "vote" && action.startsWith("vote:") && preferences.includes(action.slice(5))) {
      return { ...s, phase: "revealed", choice: action.slice(5) };
    }
    return s;
  }

  function step(s, action) {
    const next = transition(s, action);
    return next === s ? s : { ...next, history: [...s.history, action] };
  }

  function record(s, build) {
    return { build, seed: s.seed, first: s.order[0], actions: s.history };
  }

  function replay(saved, build) {
    check(
      saved &&
        saved.build === build &&
        Array.isArray(saved.actions) &&
        saved.actions.length <= 120 &&
        Object.keys(saved).length === 4,
    );
    let s = create(saved.seed, saved.first);
    for (const action of saved.actions) {
      const next = step(s, action);
      check(next !== s);
      s = next;
    }
    return s;
  }

  function report(s, build) {
    check(s.phase === "revealed" || s.phase === "stopped");
    const runs = [];
    let current = create(s.seed, s.order[0]);
    for (const action of s.history) {
      if (current.phase === "play") {
        const slot = current.index;
        const run = (runs[slot] ||= {
          position: slot + 1,
          rule: s.order[slot],
          rating: s.ratings[slot] || null,
          opportunities: 0,
          swaps: 0,
          actions: [],
        });
        if (available(current)) run.opportunities++;
        if (action.startsWith("swap:")) run.swaps++;
        if (!action.startsWith("exit:")) run.actions.push(action);
      }
      current = step(current, action);
    }
    const picked = ["first", "second"].indexOf(s.choice);
    return {
      experiment: "Tidepost / replacement preview / 1",
      design: "Within-player, matched seed. Rule comparison only. No agent treatment.",
      result: s.phase === "revealed" ? "complete" : "incomplete",
      record: record(s, build),
      runs,
      preference: s.choice,
      preferredRule: s.order[picked] || null,
      exit: s.reason,
    };
  }

  const api = Object.freeze({ create, available, nextCard, step, record, replay, report });
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.Pair = api;
})(globalThis);
