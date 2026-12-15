"use strict";

const $ = (id) => document.getElementById(id);
const data = JSON.parse($("snapshot").textContent);
const fmt = (n) => n.toLocaleString("en-US");
const percent = (n) => (n * 100).toFixed(1) + "%";
const label = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text != null) node.textContent = text;
  return node;
};
const group = (cls, ...nodes) => {
  const div = label("div", cls);
  div.append(...nodes);
  return div;
};
const para = (text, cls = "") => label("p", cls, text);
const heading = (text, level = "h3") => label(level, "", text);
const title = (text) => label("div", "kicker", text);
const btn = (text, action, cls = "") => {
  const button = label("button", cls, text);
  button.type = "button";
  button.addEventListener("click", action);
  return button;
};
const coverage = data.audit.coverage;
const plans = new Map(data.studies.map((s) => [s.id, s]));
const games = new Map(data.games.map((g) => [g.app, g]));
const kinds = {
  lead: "Store reading",
  change: "Historical change",
  report: "Player report",
  reaction: "Player reaction",
  attribution: "Player explanation",
};
const views = {
  mechanic: ["Mechanic", "Which action is legal, under what conditions, at what cost?"],
  interaction: [
    "Interaction",
    "Before commitment, ask the player to predict the result. Track the first place that prediction fails.",
  ],
  experience: [
    "Experience",
    "Ask the player what choices they believed they had. Compare their answer with the legal moves.",
  ],
  outcome: [
    "Outcome",
    "Count all eligible opportunities, actual exposures and exits. Pick the outcome window before collecting results.",
  ],
};
let study = "opening",
  view = "mechanic",
  currentGame = null,
  lab = "draw";
let active = "guide";
function show(section, focus = true) {
  if (!["guide", "games", "lab", "tests"].includes(section)) section = "guide";
  active = section;
  document.querySelectorAll("[data-view]").forEach((s) => {
    s.hidden = s.dataset.view !== section;
  });
  document.querySelectorAll("nav a").forEach((a) => {
    if (a.hash === "#" + section) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  if (location.hash !== "#" + section) history.replaceState(null, "", "#" + section);
  if (focus) {
    window.scrollTo(0, 0);
    $("content").focus({ preventScroll: true });
  }
}
function stats() {
  const items = [
    [coverage.catalog, "tagged games", "any"],
    [coverage.screened_apps, "with store readings", "screened"],
    [coverage.focus, "with patch and player notes", "focus"],
    [coverage.studies, "design questions", null],
  ];
  for (const [count, desc, level] of items) {
    const button = btn(
      "",
      () => {
        if (!level) {
          scrollQuestions();
          return;
        }
        clearFilters();
        $("depth").value = level;
        drawGames(true);
        show("games");
      },
      "stat",
    );
    button.append(label("strong", "", fmt(count)), label("span", "", desc));
    $("totals").append(button);
  }
  $("edition").textContent = data.edition.slice(0, 12);
}
function scrollQuestions() {
  $("questions").scrollIntoView({ block: "start" });
  $("question-search").focus({ preventScroll: true });
}
function selectStudy(key) {
  study = key;
  view = "mechanic";
  $("question-search").value = "";
  if ($("detail").open) $("detail").close();
  if (active !== "guide") show("guide");
  listStudies();
  renderStudy();
  $("study").scrollIntoView({ block: "start" });
  $("study").querySelector("h2").focus({ preventScroll: true });
}
function listStudies() {
  const q = $("question-search").value.toLowerCase().trim();
  const results = data.studies
    .map((s, i) => {
      const words = [
        s.title,
        ...s.terms,
        ...s.topics.map((t) => data.topics[t]),
        s.rival,
        s.conjecture,
        s.ask,
      ]
        .join(" ")
        .toLowerCase();
      const terms = q.split(/\W+/).filter((w) => w.length >= 3);
      let score = words.includes(q) && q ? 10 : 0;
      for (const w of terms) if (words.includes(w)) score++;
      return { s, i, score };
    })
    .filter((item) => !q || item.score > 0)
    .sort((a, b) => b.score - a.score);
  $("question-count").textContent = results.length + " / " + plans.size;
  $("question-list").replaceChildren(
    ...results.map(({ s, i }) => {
      const node = btn("", () => selectStudy(s.id), "question");
      node.append(
        label("span", "index", String(i + 1).padStart(2, "0")),
        label("span", "", s.title),
      );
      node.setAttribute("aria-pressed", String(s.id === study));
      return node;
    }),
  );
  if (!results.length)
    $("question-list").append(
      para("No matching plan. Try a shorter term such as draw or shop.", "empty"),
    );
}
function citation(record, back = false) {
  const meta = group(
    "meta",
    label("b", "", record.game),
    label("span", "kind " + record.kind, kinds[record.kind]),
  );
  const node = btn("", () => openNote(record, back), "citation");
  node.append(
    meta,
    para(record.statement),
    label("span", "open", record.version || "Inspect source"),
  );
  return node;
}
function renderStudy() {
  const s = plans.get(study);
  const destination = $("study");
  const subtitle = title(
    s.topics
      .map((t) => data.topics[t].split(",")[0])
      .slice(0, 2)
      .join("   ·   "),
  );
  const name = heading(s.title, "h2");
  name.tabIndex = -1;
  const controls = group("segmented lenses");
  for (const [key, [text]] of Object.entries(views)) {
    const button = btn(text, () => {
      view = key;
      renderStudy();
      $("study").querySelector('[aria-pressed="true"]').focus({ preventScroll: true });
    });
    button.setAttribute("aria-pressed", String(view === key));
    controls.append(button);
  }
  const lens = { mechanic: s.change, interaction: s.ask, experience: s.rival, outcome: s.measure }[
    view
  ];
  const card = group("lens", para(views[view][1], "muted"), para(lens, "strong"));
  const contest = group(
    "contest",
    group("", title("Hypothesis"), para(s.conjecture)),
    group("", title("Rival explanation"), para(s.rival)),
  );
  const evidence = group("evidence");
  for (const [items, name] of [
    [s.support, "What prompted it"],
    [s.counter, "Where it may fail"],
  ]) {
    const pile = group("pile", heading(name));
    for (const key of items) pile.append(citation(data.evidence[key]));
    evidence.append(pile);
  }
  const next = group("study-next", heading("Try to disprove it"));
  for (const [text, info] of [
    ["Ask first", s.ask],
    ["Change", s.change],
    ["Measure", s.measure],
    ["Reconsider if", s.falsifier],
  ]) {
    next.append(group("step", label("strong", "", text), para(info)));
  }
  const relevant = {
    opening: "draw",
    "shop-offer": "shop",
    "paid-miss": "shop",
    order: "turn",
    formation: "draw",
    "trim-or-skip": "draw",
    "text-condition": "turn",
    loop: "turn",
    targeting: "turn",
  }[s.id];
  if (relevant)
    next.append(
      btn(
        "Try a related rule example →",
        () => {
          openLab(relevant);
          show("lab");
        },
        "text-button",
      ),
    );
  const scope = para(
    "These records motivate the question. Individual reports and historical changes cannot establish a causal effect on enjoyment.",
    "small",
  );
  destination.replaceChildren(subtitle, name, controls, card, contest, evidence, scope, next);
}
function detail(content, back = false) {
  const modal = $("detail");
  $("back").hidden = !back;
  $("modal").replaceChildren(...content);
  if (!modal.open) modal.showModal();
  modal.scrollTo(0, 0);
  $("close").focus({ preventScroll: true });
}
function dialogTitle(text) {
  const t = heading(text, "h2");
  t.id = "detail-title";
  return t;
}
function property(key, value) {
  return group("prop", label("b", "", key), label("span", "", value));
}
function external(url, caption) {
  // Only user-initiated navigation to the two source hosts is available.
  const ref = new URL(url);
  if (
    ref.protocol !== "https:" ||
    !["store.steampowered.com", "api.steampowered.com"].includes(ref.host)
  )
    throw new Error("Unexpected reference");
  const link = label("a", "external", caption + " ↗");
  link.href = ref.href;
  link.target = "_blank";
  link.rel = "noopener noreferrer nofollow";
  return link;
}
function openNote(n, back) {
  const body = [
    title(kinds[n.kind]),
    dialogTitle(n.game),
    para(n.statement, "quote"),
    group("limit", title("Limit"), para(n.limit)),
  ];
  const r = n.relation;
  if (r) {
    body.push(
      heading("Recorded rule"),
      property("Build", n.version),
      property("Phase", r.phase),
      property("Operation", r.operator),
      property("When", r.when),
      property("Effect", r.effect),
      property("Prior", r.prior || "Unknown"),
    );
  }
  if (n.role) body.push(property("Store role", n.role));
  body.push(
    heading("Source record"),
    property("Key", n.key),
    property("Type", n.source),
    property(
      "Language",
      { english: "English", schinese: "Simplified Chinese", unknown: "Unspecified" }[n.language],
    ),
    property("Recorded", n.recorded?.slice(0, 10) || "No event date"),
    property("Retrieved", n.retrieved.slice(0, 10)),
    property("AppID", n.app),
    property("Byte range", "[" + n.span.start + ", " + n.span.end + ")"),
    property("Text basis", n.normalization),
    property("Body SHA-256", n.digest),
    property("Span SHA-256", n.span.sha256),
    para(
      "English paraphrase. The live record can change. Match the body hash before reusing the byte range.",
      "small",
    ),
  );
  if (n.source === "review") {
    body.push(
      para(
        "The review URL is a narrow timestamp query. Its raw response may include player profiles.",
        "small",
      ),
    );
  }
  body.push(external(n.url, "Open Steam source online"));
  if (n.studies.length)
    body.push(
      heading("Related questions"),
      ...n.studies.map((key) =>
        btn(plans.get(key).title + " →", () => selectStudy(key), "text-button related"),
      ),
    );
  detail(body, back);
}
let page = 0;
const PAGE = 12;
const gameOrder = [...games.values()].sort(
  (a, b) =>
    Number(Boolean(b.anchors.length)) - Number(Boolean(a.anchors.length)) ||
    Number(Boolean(b.leads.length)) - Number(Boolean(a.leads.length)) ||
    a.title.localeCompare(b.title, "en") ||
    a.app - b.app,
);
function openGame(g) {
  currentGame = g;
  const rows = [...g.anchors, ...g.leads].map((k) => data.evidence[k]);
  const body = [
    title("Steam AppID " + g.app),
    dialogTitle(g.title),
    para(g.tags.join(" · "), "small"),
  ];
  const t = $("topic").value;
  const visible = rows.filter((n) => !t || n.topics.includes(t));
  if (t)
    body.push(
      para(
        "Filtered by " +
          data.topics[t] +
          ". Reset filters to see every published note for this game.",
        "small",
      ),
    );
  if (!rows.length)
    body.push(
      para(
        "Catalog only. The game met the tag and release conditions. This edition has no published reading for it.",
        "limit",
      ),
    );
  for (const row of visible) body.push(citation(row, true));
  body.push(external(g.store, "Open Steam listing online"));
  detail(body);
}
function clearFilters() {
  for (const k of ["topic", "tag", "game-search"]) $(k).value = "";
  $("depth").value = "any";
}
function drawGames(reset = false) {
  if (reset) page = 0;
  const q = $("game-search").value.trim().toLowerCase();
  const tag = $("tag").value,
    topic = $("topic").value,
    depth = $("depth").value;
  const entries = gameOrder.filter((g) => {
    if (
      q &&
      !g.title.toLowerCase().includes(q) &&
      !g.alias.toLowerCase().includes(q) &&
      String(g.app) !== q
    )
      return false;
    if (tag && !g.tags.includes(tag)) return false;
    if (
      (depth === "screened" && !g.leads.length) ||
      (depth === "focus" && !g.anchors.length) ||
      (depth === "empty" && (g.leads.length || g.anchors.length))
    )
      return false;
    return (
      !topic || [...g.leads, ...g.anchors].some((k) => data.evidence[k].topics.includes(topic))
    );
  });
  const pages = Math.max(1, Math.ceil(entries.length / PAGE));
  page = Math.min(page, pages - 1);
  const current = entries.slice(page * PAGE, (page + 1) * PAGE);
  $("game-count").textContent = fmt(entries.length) + (entries.length === 1 ? " game" : " games");
  $("page").textContent = page + 1 + " / " + pages;
  $("prev").disabled = page === 0;
  $("next").disabled = page + 1 >= pages;
  const row = (g) => {
    const node = btn("", () => openGame(g), "game-row");
    const status = g.anchors.length
      ? "Patch and player"
      : g.leads.length
        ? "Store reading"
        : "Catalog only";
    const small = g.tags
      .filter((t) => t !== "Roguelike Deckbuilder")
      .slice(0, 3)
      .join(" · ");
    const count = g.anchors.length + g.leads.length;
    node.append(
      group("game-title", label("b", "", g.title), label("span", "small", small)),
      label(
        "span",
        "kind " + (g.anchors.length ? "change" : g.leads.length ? "lead" : "none"),
        status,
      ),
      label("span", "readings", count + (count === 1 ? " record" : " records")),
      label("span", "arrow", "→"),
    );
    return node;
  };
  $("games-list").replaceChildren(...current.map(row));
  if (!entries.length)
    $("games-list").append(para("No matching games. Try removing a filter.", "empty"));
}

function menu(name, id, options, value) {
  const control = label("select");
  control.id = id;
  for (const e of options) {
    const [key, text] = Array.isArray(e) ? e : [e, e];
    control.append(new Option(String(text), String(key)));
  }
  control.value = String(value);
  control.addEventListener("change", calculate);
  const box = label("label", "", name);
  box.append(control);
  return box;
}
function openLab(name) {
  lab = name;
  document
    .querySelectorAll("[data-lab]")
    .forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.lab === lab)));
  const range = (max, min = 0) => Array.from({ length: max - min + 1 }, (_, i) => i + min);
  if (lab === "draw") {
    $("lab-form").replaceChildren(
      menu("Deck size", "deck", [10, 12, 16, 20], 12),
      menu("Initial hand", "hand", range(7, 3), 4),
      menu("Starting energy", "energy", range(4, 1), 2),
    );
  } else if (lab === "turn") {
    const order = Object.keys(data.lab.orders)
      .filter((k) => k.startsWith("0-"))
      .map((key) => key.slice(2))
      .map((key) => [
        key,
        key
          .split("-")
          .map((s) => s[0].toUpperCase() + s.slice(1))
          .join(" → "),
      ]);
    $("lab-form").replaceChildren(
      menu("Starting energy", "energy", range(3), 2),
      menu("Attempted order", "order", order, "scout-charge-signal"),
    );
  } else {
    $("lab-form").replaceChildren(
      menu("Items in pool", "pool", range(12, 4), 4),
      menu("Locked slots", "locks", range(2), 1),
      menu("New items required", "new-count", range(1), 1),
      menu("Coins", "cash", range(8, 1), 5),
    );
  }
  calculate();
}
function metric(text, value, type = "") {
  const meter = label("meter", "bar-range " + type);
  meter.max = 1;
  meter.value = value;
  meter.setAttribute("aria-label", text);
  return group("number", label("div", "", text), label("b", "", percent(value)), meter);
}
function resultBox(headingText, r) {
  return group(
    "probability",
    title(headingText),
    metric("Both cards present", r.available),
    metric("Can pay for both", r.playable, "coral"),
    para(
      fmt(Number(r.payable_hands)) +
        " payable hands out of " +
        fmt(Number(r.equally_likely_hands)) +
        ".",
      "small",
    ),
  );
}
function calculate() {
  const val = (id) => $(id).value;
  const result = $("result");
  if (lab === "draw") {
    const n = Number(val("hand")),
      energy = Number(val("energy"));
    const sample = (k) => data.lab.hands[[val("deck"), k, energy].join("-")];
    const a = sample(n),
      b = sample(n + 1);
    result.replaceChildren(
      title("compare_openings"),
      heading("Two cards cost three energy together.", "h2"),
      para(
        "The deck contains two copies each of A and B. A costs 2 and B costs 1. Draw uniformly without replacement. There are no free cards, refunds or additional effects.",
      ),
      group("probabilities", resultBox(n + " cards", a), resultBox(n + 1 + " cards", b)),
      para(
        energy < 3
          ? "Drawing one more card makes the pair easier to find. Neither hand can pay for it. Raise starting energy to 3 to test that explanation."
          : "The pair is affordable whenever it appears. One more draw raises payable odds by " +
              ((b.playable - a.playable) * 100).toFixed(1) +
              " percentage points.",
        "verdict",
      ),
    );
    $("next-test").textContent =
      "Separate the hands that contain both pieces from those where the player can act. Then check targets and timing. An affordable action may still be unavailable.";
  } else if (lab === "turn") {
    const r = data.lab.orders[val("energy") + "-" + val("order")];
    const trace = group("steps");
    for (const action of r.observed_steps) {
      trace.append(
        group(
          "move",
          label("span", "index", action.step),
          label("b", "", action.card),
          label("span", "", action.before + " → " + action.after + " energy"),
          label("span", "", action.goal_still_reachable ? "Goal reachable" : "No path left"),
        ),
      );
    }
    if (r.first_invalid) {
      const issue = r.first_invalid;
      trace.append(
        group(
          "move invalid",
          label("span", "index", issue.step),
          label("b", "", issue.card),
          label(
            "span",
            "",
            issue.shortfall ? "Short by " + issue.shortfall + " energy" : "Needs Ready",
          ),
          label("span", "", "Action blocked"),
        ),
      );
    }
    const answer = r.shortest_example.length
      ? "Shortest path · " + r.shortest_example.map((s) => s.card).join(" → ")
      : "No path at this starting energy.";
    result.replaceChildren(
      title("trace_turn"),
      heading("When did the goal slip away?", "h2"),
      para(
        "Play Signal this turn. Scout spends 1 energy. Charge spends 1, restores 2 and activates Ready. Signal needs Ready and 3 energy. Energy caps at 3. Each card can be played once.",
      ),
      trace,
      para(answer, "strong"),
      para(r.interpretation, "verdict"),
    );
    $("next-test").textContent =
      "Check the earliest legal move that makes the goal unreachable. Did the interface show its consequences before the player committed?";
  } else {
    const key = ["pool", "locks", "new-count", "cash"].map(val).join("-");
    const r = data.lab.shops[key];
    result.replaceChildren(
      title("analyze_refresh"),
      heading("Does a new offer give you a real choice?", "h2"),
      para(
        "Three distinct items are visible. One desired item is outside that display. A refresh costs 2 coins. Buying the target costs another 4. Locked slots stay put.",
      ),
      group(
        "offer-metrics",
        metric("Something new¹", r.probability_new_if_refreshed),
        metric("Target shown¹", r.probability_target_if_refreshed),
        metric("Target affordable", r.probability_can_buy_target, "coral"),
      ),
      para(
        "¹ Conditional on refreshing. Each allowed unordered display has equal probability. " +
          r.target_displays +
          " of " +
          r.allowed_displays +
          " displays contain the target.",
        "small",
      ),
      para(r.interpretation, "verdict"),
    );
    $("next-test").textContent =
      "Observe whether players expected a new item, a specific item or a purchase opportunity. These are three different promises.";
  }
}
function table(columns, rows) {
  const t = label("table");
  const head = t.createTHead().insertRow();
  for (const text of columns) head.append(label("th", "", text));
  const body = t.createTBody();
  for (const row of rows) {
    const line = body.insertRow();
    for (const cell of row) line.append(label("td", "", cell));
  }
  return group("table", t);
}
function findings() {
  const a = data.audit,
    c = a.coverage,
    t = data.quality.heldout,
    s = data.search.all;
  const field = (k, h, ...nodes) => group("finding", title(k), heading(h, "h2"), ...nodes);
  const method = (k, name) => [name, s[k].hit1, s[k].hit5, s[k].reciprocal_rank_at_5.toFixed(3)];
  $("findings").append(
    field(
      "01   /   Scope",
      "Who is represented?",
      para(
        "A bounded English US Steam search returned " +
          fmt(a.discovery.app_slots) +
          " positions. After removing repeats, " +
          fmt(a.discovery.distinct) +
          " unique games remained. " +
          fmt(c.catalog) +
          " qualified by release date and tag.",
      ),
      table(
        ["Layer", "Games", "Use"],
        [
          ["Catalog only", c.catalog_only, "Discover a title"],
          ["Store readings only", c.screened_apps - c.overlap, "Find possible design parallels"],
          [
            "Patch and player notes",
            c.focus,
            "Check historical changes against individual accounts",
          ],
        ],
      ),
      para(
        "The 32 deeper cases include 27 with store readings. Of the 32, 23 had at least 2,500 reviews and none had fewer than 25. This sample leans towards well-known games.",
        "small",
      ),
    ),
    field(
      "02   /   Screening",
      "A stricter filter made a tradeoff.",
      para(
        "The same development agent audited 80 twice-accepted statements with machine decisions hidden. The initial set contained " +
          t.before.kept_supported +
          " supported items. The extra check retained " +
          t.after.kept_supported +
          " supported and " +
          t.after.kept_unsupported +
          " unsupported items, and removed " +
          t.after.lost_supported +
          " supported ones.",
      ),
      para(
        "Among 20 separate rejections, " +
          t.refused_supported +
          " were usable. Known errors were excluded before release. Later English paraphrases have no independent accuracy estimate.",
        "small",
      ),
      para(
        fmt(a.usage.all.requests) +
          " DeepSeek Flash requests cost an estimated CNY " +
          a.usage.all.peak_cny.toFixed(2) +
          " at the recorded tariff, including the routing exercise.",
        "small",
      ),
    ),
    field(
      "03   /   Search",
      "Could we recover the source?",
      para(
        "We wrote 41 English queries after reading 41 designated targets. Each query searched all 844 source-backed entries. Other relevant results may exist.",
      ),
      table(
        ["Method", "First", "Top 5", "MRR @ 5"],
        [
          method("lexical", "Keyword"),
          method("vector", "Vector"),
          method("fusion", "Rank fusion"),
          method("service", "Anchored service"),
        ],
      ),
      para(
        "MRR averages the reciprocal of the target rank, assigning zero beyond five. The default service uses term overlap. Agents may request semantic neighbors explicitly.",
        "small",
      ),
    ),
    field(
      "04   /   Agent access",
      "A fair starting point still needs a live trial.",
      para(
        "Two isolated Codex CLI threads started with the same prepared user text, game files and desktop and phone images. Only one could discover eight read-only MCP tools. The probe made nine direct protocol calls and no model turns.",
      ),
      para(
        "An identical starter passed the same five Chromium profiles and 1,000 seeds per copy. A deliberately hidden hand failed all five browser checks. These are bug checks. No AI-generated pair or human preference test has been run.",
        "small",
      ),
    ),
    field(
      "05   /   Reproduction",
      "How to read this edition",
      para(
        "The source release includes acquisition rules, typed decision records, exclusion logs, query sets, test receipts and rebuild commands. Public pages can change. The release withholds full source text, player accounts and private extraction prose.",
      ),
      property("Dataset", a.dataset),
      property("Index", data.edition),
      para(
        "This file opens locally. Only the external source links you select leave the page.",
        "small",
      ),
    ),
  );
}
for (const [id, text] of Object.entries(data.topics)) $("topic").append(new Option(text, id));
for (const name of Object.keys(data.audit.discovery.facets).sort())
  $("tag").append(new Option(name, name));
$("explore").addEventListener("click", scrollQuestions);
$("connect").addEventListener("click", () => {
  const code = (text) => label("pre", "snippet", text);
  detail([
    title("Local research service"),
    dialogTitle("Use FunAtlas with an agent"),
    para(
      "This portable viewer works on its own. The source package includes a separate MCP server for asking new questions and testing custom rules.",
    ),
    heading("1. Install a local edition"),
    para(
      "From the source directory with PostgreSQL and pgvector ready, install the dependencies and index. The first fetch downloads the pinned retrieval encoder.",
    ),
    code("uv sync --frozen\nuv run --frozen python -m funatlas.studio install --fetch"),
    heading("2. Connect over stdio"),
    para(
      "Set the tool host's working directory to the source directory. Use the included .mcp.json or configure this startup command.",
    ),
    code("uv run --offline --frozen python -m funatlas.studio.mcp"),
    heading("3. Try a first question"),
    para("Call consult_design with this input."),
    code(
      JSON.stringify(
        { question: { query: "Could more energy help an unplayable opening hand?" } },
        null,
        2,
      ),
    ),
    para(
      "Return the selected study and edition in a second call with an objection such as condition or measurement. Inspect the citation keys before carrying a historical change into your game.",
    ),
    para(
      "Eight local read-only tools are available by default. The service opens no web port and needs no model API key.",
      "small",
    ),
  ]);
});
document.querySelectorAll('a[href^="#"]').forEach((a) =>
  a.addEventListener("click", () => {
    if (location.hash === a.hash && a.hash !== "#content") show(a.hash.slice(1));
  }),
);
$("question-search").addEventListener("input", listStudies);
for (const id of ["depth", "topic", "tag", "game-search"])
  $(id).addEventListener("input", () => drawGames(true));
$("next").addEventListener("click", () => {
  page++;
  drawGames();
});
$("prev").addEventListener("click", () => {
  page--;
  drawGames();
});
$("clear").addEventListener("click", () => {
  clearFilters();
  drawGames(true);
});
$("close").addEventListener("click", () => $("detail").close());
$("back").addEventListener("click", () => openGame(currentGame));
$("related").addEventListener("click", () =>
  selectStudy({ draw: "opening", turn: "order", shop: "shop-offer" }[lab]),
);
document
  .querySelectorAll("[data-lab]")
  .forEach((b) => b.addEventListener("click", () => openLab(b.dataset.lab)));
window.addEventListener("hashchange", () => {
  if (location.hash !== "#content") show(location.hash.slice(1));
});
stats();
listStudies();
renderStudy();
drawGames();
openLab("draw");
findings();
show(location.hash.slice(1), false);
