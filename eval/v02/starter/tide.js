/* A deterministic reducer. The UI and the public tests use the same legal moves. */
(function (root) {
  "use strict";
  const cards = {
    breeze: { title: "Tailwind", art: "wind", cost: 1, miles: 2, text: "Sail 2 miles." },
    glow: {
      title: "Beacon",
      art: "lamp",
      cost: 1,
      miles: 1,
      light: 1,
      text: "Sail 1 mile. Store 1 light.",
    },
    chart: {
      title: "Night chart",
      art: "star",
      cost: 1,
      miles: 1,
      boost: 4,
      text: "Sail 1 mile. Spend 1 light for 4 more.",
    },
    sail: { title: "Full sail", art: "sail", cost: 2, miles: 5, text: "Sail 5 miles." },
    jar: {
      title: "Glow jar",
      art: "jar",
      cost: 0,
      miles: 0,
      light: 1,
      text: "Store 1 light for free.",
    },
    river: { title: "Jet stream", art: "wind", cost: 1, miles: 3, text: "Sail 3 miles." },
    lens: {
      title: "Fresnel lens",
      art: "lamp",
      cost: 1,
      miles: 2,
      light: 2,
      text: "Sail 2 miles. Store 2 light.",
    },
    moon: {
      title: "Moon path",
      art: "star",
      cost: 1,
      miles: 2,
      boost: 5,
      text: "Sail 2 miles. Spend 1 light for 5 more.",
    },
    wing: { title: "Swift wing", art: "sail", cost: 2, miles: 7, text: "Sail 7 miles." },
    firefly: {
      title: "Firefly",
      art: "jar",
      cost: 0,
      miles: 1,
      light: 1,
      text: "Sail 1 mile. Store 1 light.",
    },
  };
  for (const item of Object.values(cards)) Object.freeze(item);
  Object.freeze(cards);
  const base = [
    "breeze",
    "glow",
    "sail",
    "chart",
    "jar",
    "breeze",
    "sail",
    "glow",
    "chart",
    "breeze",
  ];
  const mail = ["river", "lens", "moon", "wing", "firefly"];
  const ports = [
    { title: "Wren Cove", goal: 12 },
    { title: "Juniper Isle", goal: 15 },
    { title: "Ember Point", goal: 18 },
  ];
  ports.forEach(Object.freeze);
  Object.freeze(ports);
  const turns = 3;
  const handSize = 4;
  const wind = 3;

  function random(state, stream) {
    let v = (state[stream] + 0x6d2b79f5) >>> 0;
    state[stream] = v;
    v = Math.imul(v ^ (v >>> 15), v | 1);
    v ^= v + Math.imul(v ^ (v >>> 7), v | 61);
    return ((v ^ (v >>> 14)) >>> 0) / 4294967296;
  }

  function shuffle(state, cards, stream) {
    const result = cards.slice();
    for (let i = result.length - 1; i > 0; i--) {
      const j = Math.floor(random(state, stream) * (i + 1));
      [result[i], result[j]] = [result[j], result[i]];
    }
    return result;
  }

  function deal(state) {
    state.wind = wind;
    state.turn++;
    while (state.hand.length < handSize) {
      if (!state.pile.length) {
        if (!state.discard.length) break;
        state.pile = shuffle(state, state.discard, "drawRng");
        state.discard = [];
      }
      state.hand.push(state.pile.pop());
    }
  }

  function depart(state) {
    state.turn = 0;
    state.miles = 0;
    state.light = 0;
    state.phase = "sail";
    state.hand = [];
    state.offers = [];
    state.discard = [];
    state.pile = shuffle(state, state.deck, "drawRng");
    deal(state);
  }

  function create(seed) {
    if (!Number.isInteger(seed) || seed < 0 || seed > 0xffffffff)
      throw new RangeError("Invalid seed");
    const state = {
      seed,
      drawRng: seed,
      offerRng: (seed ^ 0x9e3779b9) >>> 0,
      port: 0,
      deck: base.slice(),
    };
    depart(state);
    return state;
  }

  function preview(state, index) {
    if (
      state.phase !== "sail" ||
      !Number.isInteger(index) ||
      index < 0 ||
      index >= state.hand.length
    )
      return null;
    const card = cards[state.hand[index]];
    if (card.cost > state.wind) return null;
    const spend = card.boost && state.light ? 1 : 0;
    return {
      miles: card.miles + (spend ? card.boost : 0),
      wind: -card.cost,
      light: (card.light || 0) - spend,
    };
  }

  // A command is "end", "play:0".."play:3" or "take:0".."take:2".
  // Illegal commands return the original state. The reducer never mutates the caller's object.
  function step(state, command) {
    if (typeof command !== "string") return state;
    const s = structuredClone(state);
    if (state.phase === "reward" && /^take:[0-9]+$/.test(command)) {
      const choice = state.offers[Number(command.slice(5))];
      if (!choice) return state;
      s.deck.push(choice);
      s.port++;
      depart(s);
    } else if (state.phase === "sail" && command === "end") {
      if (s.turn === turns) {
        s.phase = "lost";
      } else {
        s.discard.push(...s.hand);
        s.hand = [];
        deal(s);
      }
    } else if (/^play:[0-9]+$/.test(command)) {
      const index = Number(command.slice(5));
      const delta = preview(state, index);
      if (!delta) return state;
      s.wind += delta.wind;
      s.miles += delta.miles;
      s.light += delta.light;
      s.discard.push(...s.hand.splice(index, 1));
      if (s.miles >= ports[s.port].goal) {
        s.phase = s.port === ports.length - 1 ? "won" : "reward";
        if (s.phase === "reward") s.offers = shuffle(s, mail, "offerRng").slice(0, 3);
      }
    } else {
      return state;
    }
    return s;
  }

  function replay(seed, commands) {
    if (!Array.isArray(commands) || commands.length > 100)
      throw new RangeError("Invalid voyage record");
    return commands.reduce((state, command) => {
      const next = step(state, command);
      if (next === state) throw new Error("Illegal command in voyage record");
      return next;
    }, create(seed));
  }

  const game = Object.freeze({
    create,
    step,
    preview,
    replay,
    ports,
    cards,
    turns,
    wind,
    handSize,
  });
  if (typeof module === "object" && module.exports) module.exports = game;
  else root.Tide = game;
})(globalThis);
