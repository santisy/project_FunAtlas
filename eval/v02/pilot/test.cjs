/* Mechanical compatibility only. Synthetic choices test reachability and save integrity. */
const game = require("../starter/tide.js");
const pair = require("./pair.js");
const assert = require("node:assert/strict");
const test = require("node:test");
const build = "test-build";

function run(s, commands) {
  for (const action of commands) {
    const next = pair.step(s, action);
    assert.notEqual(next, s, action);
    s = next;
  }
  return s;
}

test("a preview changes displayed information only", () => {
  for (const slot of [0, 1, 2, 3]) {
    for (const turn of [1, 2]) {
      const [blind, open] = ["concealed", "visible"].map((mode) =>
        run(pair.create(733, mode), turn === 1 ? [] : ["end"]),
      );
      assert.deepEqual(blind.game, open.game);
      assert.equal(pair.nextCard(blind), null);
      assert.equal(pair.nextCard(open), open.game.pile.at(-1));
      const before = structuredClone(open);
      const swapped = pair.step(open, "swap:" + slot);
      assert.deepEqual(open, before);
      assert.deepEqual(swapped.game, pair.step(blind, "swap:" + slot).game);
      assert.equal(swapped.game.hand[slot], pair.nextCard(open));
      assert.equal(swapped.game.discard.at(-1), open.game.hand[slot]);
      assert.equal(swapped.game.pile.length, open.game.pile.length - 1);
      assert.equal(swapped.game.wind, game.wind);
      assert.equal(pair.available(swapped), false);
      assert.equal(pair.step(swapped, "swap:2"), swapped);
      assert.equal(pair.available(pair.step(swapped, "end")), false);
    }
  }
});

test("no late swaps, forged scores, premature vote or illegal saves", () => {
  assert.throws(() => pair.create(1, "unlisted"));
  const a = pair.create(733, "visible");
  const b = run(a, ["play:0"]);
  assert(!pair.available(b));
  assert(pair.available(pair.step(b, "end")));
  const c = run(a, ["end", "end"]);
  assert(!pair.available(c));
  for (const action of [
    "swap:4",
    "swap:-1",
    "swap:01",
    "swap:",
    "take:0",
    "rate:1:1",
    "vote:first",
    "begin",
    null,
    {},
    42,
  ]) {
    assert.equal(pair.step(a, action), a);
  }
  assert.throws(() => pair.report(a, build));
  const saved = pair.record(b, build);
  assert.throws(() => pair.replay(saved, "changed"));
  assert.throws(() => pair.replay({ ...saved, extra: 1 }, build));
  assert.throws(() => pair.replay({ ...saved, actions: ["vote:first"] }, build));
  assert.throws(() => pair.replay({ ...saved, actions: Array(121).fill("end") }, build));
  const done = pair.step(c, "end");
  for (const action of ["swap:1", "rate:6:4", "rate:2:01", "vote:tie", "exit:name"]) {
    assert.equal(pair.step(done, action), done);
  }
});

test("one matched pair is required before a choice can be saved", () => {
  for (const first of ["visible", "concealed"]) {
    for (const pick of ["first", "second", "tie", "unsure"]) {
      const start = pair.create(0, first);
      const rate = run(start, ["swap:1", "end", "end", "end"]);
      assert.equal(rate.phase, "rate");
      const ready = pair.step(rate, "rate:0:2");
      assert.equal(ready.phase, "ready");
      assert.equal(ready.ratings[0].agency, null);
      const second = pair.step(ready, "begin");
      assert.deepEqual(second.game, start.game);
      assert(pair.available(second));
      assert.notEqual(second.order[second.index], first);
      const vote = run(second, ["end", "end", "end", "rate:3:4"]);
      assert.equal(vote.phase, "vote");
      assert.equal(pair.step(vote, "vote:other"), vote);
      const final = pair.step(vote, "vote:" + pick);
      assert.equal(pair.step(final, "vote:first"), final);
      const result = pair.report(final, build);
      assert.deepEqual(final, pair.replay(result.record, build));
      assert.equal(result.runs.length, 2);
      assert.equal(result.runs[0].swaps, 1);
      assert.equal(result.runs[1].swaps, 0);
      assert.equal(
        result.preferredRule,
        pick === "first" ? first : pick === "second" ? final.order[1] : null,
      );
      for (const pending of [start, rate, ready, second, vote]) {
        const abandoned = pair.step(pending, "exit:display");
        const record = pair.report(abandoned, build);
        assert.equal(record.result, "incomplete");
        assert.equal(record.preference, null);
        assert.equal(record.exit, "display");
        assert.equal(pair.step(abandoned, "vote:first"), abandoned);
      }
    }
  }
});

test("matched action traces preserve both arms for 1000 seeds", () => {
  const ends = new Set();
  const bonus = new Set();
  const swapSlots = new Set();
  const attempts = new Set();
  for (let seed = 0; seed < 1000; seed++) {
    let a = pair.create(seed, "visible");
    let b = pair.create(seed, "concealed");
    while (a.phase === "play") {
      const g = a.game;
      assert.deepEqual(g, b.game);
      assert.deepEqual([...g.hand, ...g.pile, ...g.discard].sort(), [...g.deck].sort());
      assert(g.wind >= 0 && g.wind <= 3 && g.light >= 0 && g.hand.length <= 4);
      assert(a.history.length < 55);
      let action;
      if (g.phase === "reward") {
        assert(!pair.available(a));
        const i = seed % g.offers.length;
        bonus.add(g.offers[i]);
        action = "take:" + i;
      } else if (pair.available(a) && g.turn === (seed % 3) + 1) {
        action = "swap:" + (seed % 4);
        swapSlots.add(action);
        attempts.add(g.turn);
      } else {
        const moves = g.hand.map((_, i) => [i, game.preview(g, i)]).filter(([, p]) => p);
        const score = ([, p]) => (p.miles + 1.8 * p.light) / (0.1 - p.wind);
        moves.sort((x, y) => score(y) - score(x));
        action = !moves.length || seed % 17 === 0 ? "end" : "play:" + moves[0][0];
      }
      a = pair.step(a, action);
      b = pair.step(b, action);
      if (action.startsWith("take:")) assert(pair.available(a));
    }
    assert.deepEqual(a.game, b.game);
    ends.add(a.game.phase);
    assert.deepEqual(pair.replay(pair.record(a, build), build), a);
    assert.deepEqual(pair.replay(pair.record(b, build), build), b);
  }
  assert.deepEqual(ends, new Set(["won", "lost"]));
  assert.deepEqual(attempts, new Set([1, 2]));
  assert.equal(swapSlots.size, 4);
  assert.equal(bonus.size, 5);
});
