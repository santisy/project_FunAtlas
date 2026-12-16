/* Run in the isolated maker workspace and repeat in an independent namespace.
   Compile only finite data. The browser given to the reviewer never runs maker code. */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
// The shared-draft workspace replaces this value with its fixed name/art pairs.
const original = null;

function keys(value, fields) {
  assert(value && !Array.isArray(value) && typeof value === "object", "Expected a plain object");
  assert.deepEqual(Object.keys(value).sort(), fields.slice().sort());
}
function line(text, limit, field) {
  assert(typeof text === "string" && text.trim() === text && text.length > 0 &&
    text.length <= limit && !/[<>|\x00-\x1f\u2028\u2029]/.test(text) &&
    text.split(/\s+/).every(word => word.length <= 15), field + " invalid: " + String(text).slice(0,85));
}

const input = fs.readFileSync("route.js", "utf8");
assert(Buffer.byteLength(input) < 48000, "Keep route.js under 48 KB");
const make = vm.runInNewContext('"use strict";\n' + input + '\n;route', {},
  {timeout: 1000, contextCodeGeneration: {strings: false, wasm: false}});
const data = {cards: [], tips: [], skies: {}};
const seenCards = new Map();

function cardIndex(card) {
  const key = JSON.stringify(card);
  if (!seenCards.has(key)) {
    seenCards.set(key, data.cards.length);
    data.cards.push(card);
  }
  return seenCards.get(key);
}
function tipIndex(text) {
  const index = data.tips.indexOf(text);
  return index < 0 ? data.tips.push(text) - 1 : index;
}

const outcomes = [];
let initial = null;
for (const seed of [733, 1991]) {
  const nodes = {};
  const here = path => JSON.parse(JSON.stringify(make(seed, Object.freeze([...path].map(Number)))));
  const openings = [0, 0, 0], upgrades = [0, 0];
  let won = 0, lost = 0;
  function expand(path, parent) {
    const s = here(path);
    keys(s, ["km", "fuel", "tip", "cards"]);
    const d = path.length, terminal = d === 6, reward = d === 2;
    assert(Number.isInteger(s.km) && s.km >= 0 && s.km <= 40, "Distance must be 0 to 40 km");
    assert(Number.isInteger(s.fuel) && s.fuel >= 0 && s.fuel <= 9, "Fuel must be 0 to 9");
    if (!parent) {
      assert(s.km === 0 && s.fuel === 4, "Start at 0 km with 4 fuel");
    } else if (d === 3) {
      assert(s.km === parent.km && s.fuel === parent.fuel, "Drafting can't change km or fuel");
    } else {
      assert(s.km - parent.km >= 1 && s.km - parent.km <= 9, "Fly 1 to 9 km per flight");
    }
    assert(terminal || s.km < 22, "Arrival before flight five");
    line(s.tip, 68, "tip");
    assert(Array.isArray(s.cards) && s.cards.length === (terminal ? 0 : reward ? 2 : 3),
      "Unexpected hand size");
    for (const c of s.cards) {
      keys(c, ["name", "art", "note"]);
      line(c.name, 14, "name");
      line(c.note, 34, "note");
      assert(Number.isInteger(c.art) && c.art >= 0 && c.art < 6, "Unknown art");
    }
    for (const field of ["name", "art"]) {
      assert(new Set(s.cards.map(c => c[field])).size === s.cards.length, "Duplicate card " + field);
    }
    if (original && !terminal) {
      const slots = reward ? [3,4] : [0,1, d < 2 ? 2 : 3 + Number(path[2])];
      assert.deepEqual(s.cards.map(c => [c.name,c.art]), slots.map(i => original[i]),
        "Preserve the original card names, images and positions throughout this revision");
    }
    if (d >= 3 && !terminal) {
      const offers = nodes[path.slice(0,2)].cards.map(id => data.cards[id]);
      const take = offers[+path[2]], skip = offers[1 - +path[2]];
      assert(s.cards.some(c => c.name === take.name && c.art === take.art), "Drafted card missing");
      assert(!s.cards.some(c => c.name === skip.name), "Unchosen upgrade in hand");
    }
    nodes[path] = {km: s.km, fuel: s.fuel, tip: tipIndex(s.tip), cards: s.cards.map(cardIndex)};
    if (terminal) {
      if (s.km >= 22) {
        won++;
        openings[+path[0]]++;
        upgrades[+path[2]]++;
      } else {
        lost++;
      }
      return;
    }
    for (let i = 0; i < s.cards.length; i++) expand(path + i, s);
  }
  expand("", null);
  assert.equal(Object.keys(nodes).length, 733);
  assert.equal(won + lost, 486);
  assert(openings.every(n => n > 0 && n < 162), "Every opening needs wins and losses");
  assert(upgrades.every(n => n > 0 && n < 243), "Both upgrades need wins and losses");
  assert(Object.entries(nodes).some(([p, s]) =>
    p.length === 6 && p[2] === "0" && (s.km >= 22) !== (nodes[p.slice(0,2)+"1"+p.slice(3)].km >= 22)),
    "Changing the draft pick alone must affect at least one ending");
  for (const [path, s] of Object.entries(nodes).reverse()) {
    const expected = {km: s.km, fuel: s.fuel, tip: data.tips[s.tip], cards: s.cards.map(i => data.cards[i])};
    assert.deepEqual(here(path), expected, "Repeated state differs");
  }
  if (initial) {
    assert(Object.keys(nodes).some(p => initial[p].km !== nodes[p].km || initial[p].fuel !== nodes[p].fuel),
      "Alternate weather must affect the game");
  }
  initial = nodes;
  data.skies[seed] = nodes;
  outcomes.push({seed, states: Object.keys(nodes).length, won, lost, openings, upgrades});
}
if (process.argv[2] === "--json") process.stdout.write(JSON.stringify(data) + "\n");
else console.table(outcomes);
