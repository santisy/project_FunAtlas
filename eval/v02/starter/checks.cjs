// Public compatibility checks. Direct calls exercise only existing moves.
const assert = require("node:assert/strict");
const test = require("node:test");
const game = require("./tide.js");

const cards = (s) => [...s.pile, ...s.hand, ...s.discard].sort();
function intact(s) {
  assert.deepEqual(cards(s), s.deck.slice().sort());
  assert(s.deck.every((k) => Object.hasOwn(game.cards, k)));
  assert(s.wind >= 0 && s.light >= 0 && s.miles >= 0);
  assert(s.turn >= 1 && s.turn <= game.turns);
  assert(game.ports[s.port]);
}

test("opening hands use a deterministic seed and do not share arrays", () => {
  const a = game.create(733);
  const b = game.create(733);
  assert.deepEqual(a, b);
  assert.notEqual(a.hand, b.hand);
  a.hand.pop();
  assert.deepEqual(b, game.create(733));
  assert.throws(() => game.create(-1));
  assert.throws(() => game.create(2 ** 32));
  assert.throws(() => game.create(1.2));
});

test("bad inputs cannot spend wind or change the deck", () => {
  const a = game.create(0);
  for (const choice of [null, {}, "", "take:0", "play:-1", "play:100", "play:3e0", "play:1.5"]) {
    assert.equal(game.step(a, choice), a);
    assert.deepEqual(game.create(0), a);
  }
  assert.throws(() => game.replay(733, ["take:0"]));
});

test("ending all three turns without sailing ends the run", () => {
  const a = game.replay(123, Array(game.turns).fill("end"));
  intact(a);
  assert.equal(a.phase, "lost");
  for (const key of ["play:0", "take:0", "end"]) assert.equal(game.step(a, key), a);
});

test("the next hand and stored light survive replay", () => {
  const s = game.create(733);
  const slot = s.hand.findIndex((k) => game.cards[k].light);
  assert(slot >= 0);
  const lit = game.step(s, "play:" + slot);
  assert(lit.light > s.light);
  const next = game.step(lit, "end");
  assert.equal(next.light, lit.light);
  assert.equal(next.wind, game.wind);
  assert.deepEqual(next, game.replay(733, ["play:" + slot, "end"]));
  assert.equal(s.turn, 1);
});

test("seed sweep conserves cards, handles rewards and terminates", () => {
  const count = Number(process.env.SEEDS || 200);
  const phases = new Set();
  for (let seed = 0; seed < count; seed++) {
    let s = game.create(seed);
    const history = [];
    let moves = 0;
    while (s.phase !== "won" && s.phase !== "lost") {
      intact(s);
      assert(++moves <= 90);
      let action = "end";
      if (s.phase === "reward") {
        phases.add("reward");
        assert.equal(s.offers.length, new Set(s.offers).size);
        assert(s.offers.length > 0);
        action = "take:" + (seed % s.offers.length);
      } else {
        assert.equal(s.phase, "sail");
        const legal = s.hand.map((_, i) => ({ i, p: game.preview(s, i) }));
        for (const { i, p } of legal) {
          if (!p) assert.equal(game.step(s, "play:" + i), s);
        }
        const score = (p) => (p.miles + 1.8 * p.light) / (0.1 - p.wind);
        const playable = legal.filter((e) => e.p).sort((a, b) => score(b.p) - score(a.p));
        if (playable.length && seed % 17 !== 0) action = "play:" + playable[0].i;
      }
      const prev = structuredClone(s);
      const next = game.step(s, action);
      assert.notEqual(s, next);
      assert.deepEqual(s, prev);
      history.push(action);
      s = next;
    }
    intact(s);
    phases.add(s.phase);
    assert.deepEqual(game.replay(seed, history), s);
    assert.equal(game.step(s, "end"), s);
  }
  assert.deepEqual(phases, new Set(["reward", "won", "lost"]));
});
