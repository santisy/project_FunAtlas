const $ = (id) => document.getElementById(id);
const fmt = (n) => n.toLocaleString("en-US");
const pl = (n, s) => `${fmt(n)} ${s}${n === 1 ? "" : "s"}`;
const sum = (rows, key) => rows.reduce((total, row) => total + row[key], 0);
const clean = (value) => String(value).normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase();
const order = new Intl.Collator("en", { numeric: true, sensitivity: "base" });
const names = {
  deckbuilder: "Deckbuilder",
  puzzle: "Puzzle",
  management: "Management",
  idle: "Idle",
  arcade: "Arcade",
  tabletop: "Tabletop",
};
const roles = {
  review: "Steam review",
  discussion: "Public discussion",
  announcement: "Developer update",
  wiki: "Wikipedia rule",
  store: "Store lead",
};
const labels = { original: "Original group", depth: "Depth sample", light: "Light sample" };
const sampleNames = {
  steam: "Deckbuilders · first pass",
  supplement: "Deckbuilders · extra pass",
  depth: "Five groups · deep",
  light: "Five groups · light",
  forum: "Public discussions",
};
function sampleOf(row) {
  return row.screening?.stage === "casual" ? byApp.get(row.app).design_sample : row.screening?.stage;
}
const playerAccount = (n) => n.source === "review" || n.source === "discussion";
const hasDetail = (n) => Boolean(playerAccount(n) && n.experience?.condition && n.experience.response);
const languages = { english: "English", schinese: "Simplified Chinese", unknown: "Unspecified" };
const languageGroups = {
  "only-english": "English reviews only",
  "both-languages": "Reviews in both languages",
  "only-schinese": "Simplified Chinese reviews only",
};
const loopText = {
  clear: "The listing check found two supporting phrases.",
  partial: "The listing describes part of this loop or a related mechanism.",
  unclear: "The listing did not establish this loop.",
  invalid: "The classifier returned an invalid structure.",
  unmatched: "A supporting phrase failed the exact text check.",
  changed: "The description differed from its original digest.",
  empty: "There was no usable description.",
  oversize: "The description exceeded the reading limit.",
  missing: "The source was unavailable.",
};
const filters = {
  noted: (g) => g.notes.some((r) => r.source !== "store"),
  player: (g) => g.players > 0,
  detail: (g) => g.notes.some(hasDetail),
  recent: (g) => g.notes.some((n) => playerAccount(n) && n.year === data.cutoff.slice(0, 4)),
  dev: (g) => g.updates > 0,
  wiki: (g) => g.rules > 0,
  both: (g) => g.players > 0 && g.updates > 0,
  deep: (g) => g.players >= 10,
  several: (g) => g.player_documents >= 3,
  broad: (g) => g.review_documents >= 10 && g.review_topics >= 3,
  views: (g) => g.views.length > 0,
  agreed: (g) => g.views.some((v) => v.assessment?.masked_pass === true),
  disputed: (g) => g.views.some((v) => v.assessment?.masked_pass === false),
  timeline: (g) => g.timeline.length > 0,
  loop: (g) => g.listing_loop === "clear",
  empty: (g) => g.notes.length === 0,
  "only-english": (g) => g.english && !g.schinese,
  "only-schinese": (g) => g.schinese && !g.english,
  "both-languages": (g) => g.english && g.schinese,
};

function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
}
function button(cls, text, action) {
  const b = el("button", cls, text);
  b.type = "button";
  b.addEventListener("click", action);
  return b;
}
function link(url, text) {
  const a = el("a", "", `${text} ↗`);
  const target = new URL(url);
  if (target.protocol !== "https:") throw Error("Invalid source link");
  a.href = target.href;
  a.rel = "noopener noreferrer";
  a.target = "_blank";
  return a;
}
function fold(title, ...children) {
  const box = el("details");
  box.append(el("summary", "", title), ...children);
  return box;
}
function fields(values) {
  const content = el("dl");
  for (const [term, value] of Object.entries(values)) {
    if (value !== undefined && value !== null && value !== "") {
      content.append(el("dt", "", term), el("dd", "", String(value)));
    }
  }
  return content;
}
function showPage(id) {
  for (const btn of document.querySelectorAll("[data-page]")) {
    const active = btn.dataset.page === id;
    $(btn.dataset.page).hidden = !active;
    if (active) btn.setAttribute("aria-current", "page");
    else btn.removeAttribute("aria-current");
  }
  $("main").focus({ preventScroll: true });
  window.scrollTo(0, 0);
}

let data,
  games,
  byApp,
  byKey,
  selected,
  results = [],
  rendered = 0,
  timer;
function index(snapshot) {
  data = snapshot;
  $("measure").querySelector('[value="recent"]').textContent = "Players in " + data.cutoff.slice(0, 4);
  games = data.games;
  byApp = new Map(games.map((g) => [g.app, g]));
  byKey = new Map(data.evidence.map((r) => [r.key, r]));
  for (const g of games) {
    g.notes = [];
    g.views = [];
    g.timeline = [];
    g.titleIndex = clean(g.title);
    g.terms = `${g.app} ${g.titleIndex}`;
  }
  for (const row of data.evidence) {
    const words = [
      row.key,
      row.statement,
      row.experience?.mechanic,
      ...row.topics.map((t) => data.topics[t]),
    ];
    row.search = clean(words.join(" "));
    row.year = row.recorded?.slice(0, 4) || "";
    byApp.get(row.app).notes.push(row);
  }
  for (const item of data.views) byApp.get(byKey.get(item.positive).app).views.push(item);
  for (const item of data.timeline) byApp.get(byKey.get(item.change).app).timeline.push(item);
  for (const g of games) {
    g.players = g.notes.filter(playerAccount).length;
    for (const lang of ["english", "schinese"]) {
      g[lang] = g.notes.some((n) => n.source === "review" && n.language === lang);
    }
    g.updates = g.notes.filter((n) => n.source === "announcement").length;
    g.rules = g.notes.filter((n) => n.source === "wiki").length;
    g.notes.sort((a, b) => (b.recorded || "").localeCompare(a.recorded || "") || a.key.localeCompare(b.key));
  }
}
function bar(part, total) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("class", "bar");
  svg.setAttribute("aria-hidden", "true");
  for (const [value, fill] of [
    [total, "#dce7df"],
    [part, "#007565"],
  ]) {
    const rect = document.createElementNS(ns, "rect");
    rect.setAttribute("width", `${(100 * value) / total}%`);
    rect.setAttribute("height", "100%");
    rect.setAttribute("fill", fill);
    svg.append(rect);
  }
  return svg;
}
function coverage() {
  const measure = $("measure").value;
  const count = filters[measure];
  $("segment").textContent = $("measure").selectedOptions[0].text;
  $("chart").replaceChildren();
  for (const [key, label] of Object.entries(names)) {
    const group = games.filter((g) => g.genre === key);
    const total = group.length,
      n = group.filter(count).length;
    const params =
      measure === "recent"
        ? { group: key, source: "players", year: data.cutoff.slice(0, 4), sort: "recent" }
        : measure === "detail"
          ? { group: key, source: "detail" }
          : { group: key, depth: measure };
    const b = button("barrow", "", () => openLibrary(params));
    b.disabled = n === 0;
    b.setAttribute("aria-label", `${label}, ${fmt(n)} of ${fmt(total)} titles. Open games.`);
    const value = el("span", "value", fmt(n));
    value.append(el("small", "", ` / ${fmt(total)}`));
    b.append(el("span", "", label), bar(n, total), value, el("span", "arrow", "→"));
    $("chart").append(b);
  }
  const tips = {
    player: "Player accounts include Steam reviews and public discussions.",
    detail:
      "Both fields occur in one account. Use them to find a statement, then check what actually happened.",
    recent: `Reviews and discussions posted since January, up to the ${data.cutoff} cutoff.`,
    dev: "An update is an announced change in a particular version.",
    both: "A game can have both sources without a match on the same rule.",
    wiki: "Each rule describes a particular Wikipedia revision.",
    deep: "This counts games with at least ten retained player accounts.",
    several:
      "Each distinct review or discussion text counts once per game. Several texts may come from one person.",
    broad:
      "Ten or more distinct Steam review texts covering at least three mechanic topics. This includes older retained reviews.",
    loop: "Flash found phrases for both gameplay criteria. This is a discovery aid.",
    empty: "These games have metadata and no retained notes or store leads.",
  };
  $("chartInfo").textContent = `${tips[measure]} Select a row to see the games.`;
}

function mechanics() {
  const groups = Object.keys(names);
  const more = $("mapMore");
  const source = $("mapSource");
  $("mapLabels").append(el("span", "", "Mechanic"), ...Object.values(names).map((g) => el("span", "", g)));
  function draw() {
    const mode = source.value;
    const label = source.selectedOptions[0].text;
    const cells = data.counts[mode];
    const total = (t) => Object.values(cells[t]).reduce((a, b) => a + b, 0);
    const topics = Object.keys(cells).sort(
      (a, b) => total(b) - total(a) || order.compare(data.topics[a], data.topics[b]),
    );
    const full = more.getAttribute("aria-expanded") === "true";
    $("mapRows").replaceChildren();
    for (const topic of topics.slice(0, full ? topics.length : 6)) {
      const line = el("div", "mapRow");
      const mechanic = data.topics[topic];
      line.append(el("h3", "", mechanic));
      for (const group of groups) {
        const n = cells[topic][group];
        const shade = n === 0 ? 0 : n < 10 ? 1 : n < 50 ? 2 : n < 100 ? 3 : 4;
        const cell = button("shade" + shade, "", () => openLibrary({ group, topic, source: mode }));
        cell.disabled = !n;
        cell.dataset.group = group;
        cell.dataset.topic = topic;
        cell.dataset.games = n;
        cell.setAttribute("aria-label", `${mechanic}, ${names[group]}, ${label}, ${pl(n, "game")}`);
        cell.append(el("span", "", names[group]), el("b", "", fmt(n)));
        line.append(cell);
      }
      $("mapRows").append(line);
    }
    more.textContent = full
      ? "Show the six most covered mechanics ↑"
      : `Show all ${topics.length} mechanics ↓`;
  }
  more.onclick = () => {
    more.setAttribute("aria-expanded", String(more.getAttribute("aria-expanded") !== "true"));
    draw();
    if (more.getAttribute("aria-expanded") === "false") $("mechanicTitle").scrollIntoView({ block: "start" });
  };
  source.onchange = draw;
  draw();
}

function overview() {
  const count = (tag) => games.filter(filters[tag]).length;
  $("intro").textContent =
    fmt(count("noted")) +
    " games have at least one player account, dated change or gameplay rule. See how much each group can tell you.";
  for (const [title, n, sub, params] of [
    ["Games listed", games.length, "Six discovery groups", {}],
    [
      "Player accounts",
      sum(games, "players"),
      `Across ${pl(count("player"), "game")}`,
      { source: "players" },
    ],
    [
      "Dated changes",
      sum(games, "updates"),
      `Across ${pl(count("dev"), "game")}`,
      { source: "announcement" },
    ],
    ["Gameplay rules", sum(games, "rules"), `Across ${pl(count("wiki"), "game")}`, { source: "wiki" }],
  ]) {
    const b = button("metric", "", () => openLibrary(params));
    b.append(el("span", "", title), el("strong", "", fmt(n)), el("small", "", sub));
    $("numbers").append(b);
  }
  for (const [key, label] of [
    ["review_inputs", "Distinct Steam reviews"],
    ["news_inputs", "Distinct update entries"],
    ["forum_inputs", "Discussion posts"],
    ["new_notes", "New notes from these sources"],
  ]) {
    const line = el("div");
    line.append(el("span", "", label), el("b", "", fmt(sum(games, key))));
    $("raw").append(line);
  }
  $("measure").onchange = coverage;
  $("explore").onclick = () => openLibrary();
  $("showMethod").onclick = () => showPage("methods");
  coverage();
  examples();
}

function assessment(item) {
  const result = item.assessment;
  const body = el("p", "fine assessment");
  body.dataset.verdict = result.masked_pass ? "agreed" : "disputed";
  body.dataset.panel = result.id;
  const title = result.masked_pass
    ? "Both AI reviews support this pairing"
    : "AI reviews disagree on this pairing";
  body.append(el("b", "", title), document.createTextNode(result.rationale));
  return body;
}

function examples() {
  const cases = [];
  for (let i = 0; i < Math.max(data.views.length, data.timeline.length); i++) {
    if (data.views[i]) cases.push(data.views[i]);
    if (data.timeline[i]) cases.push(data.timeline[i]);
  }
  if (!cases.length) {
    $("case").append(
      el("h2", "", "Inspect a single account"),
      button("text", "Find records →", () => openLibrary({ depth: "player" })),
    );
    $("prev").parentElement.hidden = true;
    return;
  }
  let at = 0;
  function display() {
    const item = cases[at];
    const pair = Boolean(item.positive);
    const entries = pair ? [item.positive, item.negative] : [item.review, item.change];
    const first = byKey.get(entries[0]),
      game = byApp.get(first.app);
    $("position").textContent = `${at + 1} / ${cases.length}`;
    const panel = $("case");
    panel.replaceChildren(el("h2", "", game.title), el("p", "topic", item.mechanic));
    for (const [i, key] of entries.entries()) {
      const row = byKey.get(key);
      const label = pair
        ? i
          ? "A criticism"
          : "A benefit"
        : `${roles[row.source]} · ${row.recorded.slice(0, 10)}`;
      const point = el("div", i ? "point alt" : "point");
      point.append(el("b", "", label), el("p", "", row.statement));
      panel.append(point);
    }
    if (item.assessment) panel.append(assessment(item));
    else {
      panel.append(
        el(
          "p",
          "fine",
          pair
            ? "These accounts may concern different conditions. Their frequency among players is unknown."
            : "Related reports can concern different builds. Dates do not establish a cause.",
        ),
      );
    }
    panel.append(
      button("text", "Inspect both sources →", () => openLibrary({ query: String(game.app) }, entries)),
    );
  }
  $("prev").onclick = () => {
    at = (at + cases.length - 1) % cases.length;
    display();
  };
  $("next").onclick = () => {
    at = (at + 1) % cases.length;
    display();
  };
  display();
}

function sources(row, inside) {
  if (row.wiki) {
    const w = row.wiki;
    const c = el("p", "credit");
    c.append(
      `${w.credit} `,
      link(w.url, "Revision"),
      " · ",
      link(w.history, "Contributors"),
      " · ",
      link(w.license_url, "CC BY-SA 4.0"),
      " ",
      w.changes,
    );
    inside.append(c);
  }
  const attrs = fields({
    "Evidence key": row.key,
    "Source language": languages[row.language],
    Recorded: row.recorded,
    Edited: row.edited !== row.recorded ? row.edited : null,
    Retrieved: row.retrieved,
    Version: row.version,
    "Review marked early access": row.early_access === undefined ? null : row.early_access ? "Yes" : "No",
    "Overall Steam review":
      row.recommended === undefined ? null : row.recommended ? "Recommended" : "Not recommended",
    "Normalized source": row.normalization,
    "Source SHA-256": row.digest,
    "UTF-8 byte range": `[${row.span.start}, ${row.span.end})`,
    "Passage SHA-256": row.span.sha256,
    "Update phase": row.relation?.phase,
    Operation: row.relation?.operator,
  });
  const box = fold("Source, checks & evidence key", attrs);
  if (row.screening) {
    const t = row.screening;
    box.append(
      el(
        "p",
        "",
        t.stage === "backfill"
          ? "The optional update includes this record after model checks and a separate assistant review against the original passage."
          : "The passage passed extraction, source alignment, a separate challenge, field checks and two admission checks. The last review used Flash deliberation.",
      ),
    );
    box.append(
      fields({
        "Collection pass": t.stage === "backfill" ? "Optional update · round " + (row.batch === "first" ? 1 : 2) : sampleNames[sampleOf(row)],
        Sample: t.sample,
        "Independent reading": t.appraisal_disputed ? "Appraisal disagreement" : "Aligned",
        "Attached fields": t.appraisal_unsupported ? "No supported appraisal" : "Passed field check",
        "Final request SHA-256": t.final_request_sha256,
        "Extra assessment": t.assistant_checks.length
          ? `Assistant review in ${t.assistant_checks.join(", ")}`
          : "No separate judgment shown",
      }),
    );
  } else if (row.wiki) {
    box.append(
      el(
        "p",
        "",
        "This rule is an adaptation of the recorded gameplay section. Article revisions are separate from game versions.",
      ),
    );
  } else if (!data.quality.preview) {
    box.append(
      el(
        "p",
        "",
        row.source === "store"
          ? "This discovery lead comes from a listing in the earlier edition."
          : "This record came from the earlier evidence edition and follows its review process.",
      ),
    );
  }
  if (row.source === "review") {
    box.append(
      el(
        "p",
        "fine",
        "The source link queries a narrow time window and can return several reviews or none. Recheck the digest before quoting a review.",
      ),
    );
  }
  const actions = el("div", "buttons");
  actions.append(
    link(
      row.wiki ? row.wiki.identity.url : row.url,
      row.wiki ? "Game identity" : row.source === "review" ? "Review query" : "Open source",
    ),
  );
  const status = el("span", "fine");
  status.setAttribute("role", "status");
  actions.append(
    button("text", "Copy key", async () => {
      try {
        await navigator.clipboard.writeText(row.key);
        status.textContent = "Key copied";
      } catch {
        const range = document.createRange();
        range.selectNodeContents(attrs.querySelector("dd"));
        const selection = window.getSelection();
        selection.removeAllRanges();
        selection.addRange(range);
        status.textContent = "Key selected. Copy it with your keyboard.";
      }
    }),
    status,
  );
  box.append(actions);
  inside.append(box);
}
function note(row) {
  const node = el("article", "note");
  node.dataset.key = row.key;
  const meta = el("div", "tags");
  meta.append(el("span", `tag ${row.source}`, roles[row.source]));
  if (row.recorded) meta.append(el("span", "tag", row.recorded.slice(0, 10)));
  if (row.source === "review") meta.append(el("span", "tag", languages[row.language]));
  if (row.discussion) {
    meta.append(
      el("span", "tag", row.discussion.build === "demo_or_prototype" ? "Demo or prototype" : "Build unknown"),
    );
  } else if (row.early_access) meta.append(el("span", "tag", "Early access"));
  for (const t of row.topics) meta.append(el("span", "tag", data.topics[t]));
  node.append(meta, el("p", "statement", row.statement));
  if (row.experience) {
    const x = row.experience;
    node.append(
      fields({
        Mechanic: x.mechanic,
        When: x.condition,
        Response: x.response,
        "Overall Steam review":
          typeof row.recommended === "boolean" ? (row.recommended ? "Recommended" : "Not recommended") : null,
        "Reaction to this rule": x.stance === "unassessed" ? "Unassessed" : x.stance,
      }),
    );
  }
  if (row.experience?.condition || row.experience?.response) {
    node.append(
      el(
        "p",
        "fine",
        "When and Response are search cues. Check the full statement for timing, goals and outcomes.",
      ),
    );
  }
  node.append(el("p", "fine", row.limit));
  sources(row, node);
  return node;
}

function threads(g, node) {
  if (!g.views.length && !g.timeline.length) return;
  const depth = $("depth").value;
  const restricted = ["agreed", "disputed"].includes(depth);
  const section = el("div", "thread");
  section.append(el("h3", "", "Connected accounts across all sources and years"));
  const add = (item, keys, caption) => {
    const body = el("div");
    if (item.assessment) body.append(assessment(item));
    else body.append(el("p", "fine", caption));
    for (const k of keys) {
      const n = byKey.get(k);
      body.append(
        el(
          "p",
          "",
          `${roles[n.source] + (n.recorded ? ` · ${n.recorded.slice(0, 10)}` : "")} — ${n.statement}`,
        ),
      );
    }
    body.append(
      button("text", "Show just these records →", () => openLibrary({ query: String(g.app) }, keys)),
    );
    const status = item.assessment ? (item.assessment.masked_pass ? "Supported twice" : "Disputed") : "";
    section.append(fold(status ? status + " · " + item.mechanic : item.mechanic, body));
  };
  for (const item of g.views) {
    if (restricted && item.assessment?.masked_pass !== (depth === "agreed")) continue;
    add(
      item,
      [item.positive, item.negative],
      "Two accounts with different appraisals. They may concern different play conditions.",
    );
  }
  for (const item of restricted ? [] : g.timeline) {
    add(
      item,
      [item.review, item.change],
      (item.relation === "same_operation" ? "Same operation" : "Related obstacle") +
        ". The posting dates cannot identify the exact build that a reviewer played.",
    );
  }
  node.append(section);
  if (restricted || depth === "views" || depth === "timeline") {
    const i = depth === "timeline" ? g.views.length : 0;
    section.querySelectorAll("details")[i].open = true;
  }
}
function displayGame(result, pairKeys) {
  const { game: g, notes } = result;
  selected = g.app;
  for (const b of document.querySelectorAll("button.game"))
    b.setAttribute("aria-current", String(+b.dataset.app === selected));
  const view = $("detail");
  view.replaceChildren(el("p", "eyebrow", `${names[g.genre]} · AppID ${g.app}`), el("h2", "", g.title));
  const info = el("div", "info");
  info.append(
    el(
      "p",
      "",
      pl(g.players, "player account") +
        " · " +
        pl(g.updates, "dated change") +
        " · " +
        pl(g.rules, "gameplay rule"),
    ),
  );
  const source = fold(
    "Sampling & listing checks",
    el(
      "p",
      "",
      labels[g.design_sample] +
        ". " +
        loopText[g.listing_loop] +
        " A listing can omit a rule that is present in the game.",
    ),
    fields({
      "Steam reviews": fmt(g.review_inputs),
      "Update entries": fmt(g.news_inputs),
      "Discussion posts": fmt(g.forum_inputs),
      "Candidate passages": fmt(g.candidates),
      "New notes from these inputs": fmt(g.new_notes),
      "Distinct player texts retained": fmt(g.player_documents),
      "Distinct Steam reviews retained": fmt(g.review_documents),
      "Topics in those reviews": fmt(g.review_topics),
    }),
    el(
      "p",
      "fine",
      "Input counts are bounded samples. Retained texts include earlier reviews. Text hashes cannot identify distinct people.",
    ),
    link(`https://store.steampowered.com/app/${g.app}/?l=english`, "Steam listing"),
  );
  info.append(source);
  view.append(info);
  if (g.extra?.length) {
    view.append(
      button("text", `See ${pl(g.extra.length, "additional review")} in the optional updates →`, () => {
        showPage("coverage");
        openUpdate(String(g.app));
      }),
    );
  }
  if (!g.notes.length) {
    source.open = true;
    view.append(el("p", "fine", "Catalog only. No gameplay note or store lead was retained for this game."));
    view.append(
      button("text", "Find games in this group with notes →", () =>
        openLibrary({ group: g.genre, depth: "noted" }),
      ),
    );
    return;
  }
  let showing = notes;
  if (pairKeys) {
    showing = pairKeys.map((key) => byKey.get(key));
    const link = g.views.find((v) => v.positive === pairKeys[0] && v.negative === pairKeys[1]);
    if (link?.assessment) view.append(assessment(link));
    view.append(
      button("text", `← Show all ${fmt(g.notes.length)} records for this game`, () => displayGame(result)),
    );
  } else threads(g, view);
  const heading = el(
    "h3",
    "",
    pairKeys ? "Two linked records" : `${fmt(showing.length)} of ${pl(g.notes.length, "record")}`,
  );
  heading.id = "noteHeading";
  const body = el("div", pairKeys ? "compared" : "");
  let n = 0;
  const next = button("plain", "Show more records", add);
  function add() {
    for (const item of showing.slice(n, n + 8)) body.append(note(item));
    n += 8;
    next.hidden = n >= showing.length;
  }
  view.append(heading, body, next);
  add();
}
function selectGame(result) {
  displayGame(result);
  const detail = $("detail");
  if (innerWidth <= 780 || detail.getBoundingClientRect().top < 0) detail.scrollIntoView({ block: "start" });
  if (innerWidth <= 780) detail.focus({ preventScroll: true });
}
function listMore() {
  for (const result of results.slice(rendered, rendered + 26)) {
    const { game: g, notes } = result;
    const b = button("game", "", () => selectGame(result));
    b.dataset.app = g.app;
    b.setAttribute("aria-current", String(selected === g.app));
    b.append(
      el("b", "", g.title),
      el("span", "", `${names[g.genre]} · ${notes.length ? pl(notes.length, "record") : "Catalog only"}`),
    );
    $("list").append(b);
  }
  rendered += 26;
  $("more").hidden = rendered >= results.length;
}
function matchesSource(row, source) {
  if (source.startsWith("field-"))
    return !!row.screening && (source === "field-all" || source === "field-" + row.source);
  if (source.startsWith("sample-")) return source === "sample-" + sampleOf(row);
  if (source === "players") return playerAccount(row);
  if (source === "detail") return hasDetail(row);
  if (source.startsWith("vote-")) return reaction(row) === source;
  if (source.startsWith("lang-")) return row.source === "review" && source === "lang-" + row.language;
  return row.source === source;
}
function search(pairKeys) {
  clearTimeout(timer);
  for (const select of document.querySelectorAll(".filters select")) {
    select.previousElementSibling.textContent = select.selectedOptions[0].text;
  }
  const text = clean($("query").value.trim());
  const terms = text.split(/\s+/u).filter(Boolean);
  const group = $("group").value,
    source = $("source").value,
    depth = $("depth").value,
    year = $("year").value,
    topic = $("topic").value;
  const sort = $("sort").value;
  results = [];
  for (const g of games) {
    if ((group && g.genre !== group) || (depth && !filters[depth](g))) continue;
    const other = terms.filter((t) => !g.terms.includes(t));
    const notes =
      !other.length && !topic && !source && !year
        ? g.notes
        : g.notes.filter(
            (n) =>
              (!source || matchesSource(n, source)) &&
              (!year || n.year === year) &&
              (!topic || n.topics.includes(topic)) &&
              other.every((t) => n.search.includes(t)),
          );
    if (!notes.length && (other.length || source || topic || year)) continue;
    const score = !text
      ? 0
      : text === String(g.app) || text === g.titleIndex
        ? 3
        : notes.some((n) => text === n.key)
          ? 2
          : other.length
            ? 0
            : 1;
    results.push({ game: g, notes, score });
  }
  results.sort(
    (a, b) =>
      (sort === "relevance" && b.score - a.score) ||
      (sort === "recent" && (b.notes[0]?.recorded || "").localeCompare(a.notes[0]?.recorded || "")) ||
      (sort !== "title" && b.notes.length - a.notes.length) ||
      order.compare(a.game.title, b.game.title) ||
      a.game.app - b.game.app,
  );
  $("found").textContent = pl(results.length, "game");
  const scope = [
    data.groups[group],
    depth && $("depth").selectedOptions[0].text,
    source && $("source").selectedOptions[0].text,
    data.topics[topic],
    year,
  ].filter(Boolean);
  const counts = pl(
    results.reduce((n, r) => n + r.notes.length, 0),
    "matching record",
  );
  const when =
    year && source === "store"
      ? "Store leads have no publication date. Choose All dates to see them."
      : year || sort === "recent"
        ? "Dates refer to the original post, announcement or Wikipedia revision. Collection dates and later edits are separate."
        : "";
  $("dates").hidden = !scope.length && !when;
  $("dates").textContent = [counts, ...scope].join(" · ") + (when ? ". " + when : "");
  $("list").replaceChildren();
  $("games").scrollTop = 0;
  rendered = 0;
  listMore();
  if (results.length) {
    displayGame(results[0], pairKeys);
  } else {
    $("detail").replaceChildren(
      el("h2", "", "No matching games"),
      el("p", "", "Try fewer words or remove a date, source, mechanic or coverage filter."),
      button("text", "Reset the library →", () => openLibrary()),
    );
  }
}
function openLibrary(params = {}, pairKeys) {
  for (const id of ["query", "group", "source", "topic", "depth", "year"]) $(id).value = params[id] || "";
  $("sort").value = params.sort || "relevance";
  search(pairKeys);
  showPage("library");
  if (pairKeys) {
    const detail = $("detail");
    detail.scrollIntoView({ block: "start" });
    detail.focus({ preventScroll: true });
  }
}
function library() {
  const years = new Set(data.evidence.map((r) => r.year).filter(Boolean));
  for (const year of [...years].sort().reverse()) $("year").add(new Option(year, year));
  for (const key of Object.keys(data.groups)) $("group").add(new Option(names[key], key));
  for (const [key, name] of Object.entries(data.topics)) $("topic").add(new Option(name, key));
  // Native menus keep keyboard and touch behavior. Their closed labels cannot
  // wrap, so give the current choice a visible, multiline caption.
  for (const select of document.querySelectorAll(".filters select")) {
    const frame = el("span", "choice");
    const caption = el("span", "choice-caption", select.selectedOptions[0].text);
    caption.setAttribute("aria-hidden", "true");
    select.replaceWith(frame);
    frame.append(caption, select);
  }
  $("more").onclick = listMore;
  $("reset").onclick = () => openLibrary();
  $("query").oninput = () => {
    clearTimeout(timer);
    timer = setTimeout(() => search(), 115);
  };
  for (const key of ["group", "topic", "source", "depth", "year", "sort"]) $(key).onchange = () => search();
}

function step(parent, number, title, text) {
  const line = el("div", "step"),
    main = el("div");
  main.append(el("h3", "", title), el("p", "", text));
  line.append(el("span", "", number), main);
  $(parent).append(line);
}
function reaction(row) {
  if (row.source !== "review" || typeof row.recommended !== "boolean") return "";
  const stance = row.experience?.stance;
  if (stance !== "positive" && stance !== "negative") return "";
  return `vote-${row.recommended ? "up" : "down"}-${stance}`;
}
function reactions() {
  const counts = new Map();
  for (const record of data.evidence) {
    const key = reaction(record);
    if (key) counts.set(key, (counts.get(key) || 0) + 1);
  }
  for (const [direction, label] of [
    ["up", "Recommended"],
    ["down", "Not recommended"],
  ]) {
    const row = el("tr");
    const head = el("th", "", label);
    head.scope = "row";
    row.append(head);
    for (const [stance, phrase] of [
      ["positive", "Liked rule"],
      ["negative", "Disliked rule"],
    ]) {
      const code = `vote-${direction}-${stance}`;
      const count = counts.get(code) || 0;
      const title = label + " · " + phrase;
      $("voteFilters").append(new Option(title, code));
      const different = (stance === "positive") !== (direction === "up");
      const action = button(different ? "opposite" : "", fmt(count), () => openLibrary({ source: code }));
      action.setAttribute("aria-label", fmt(count) + " reviews · " + title);
      action.dataset.filter = code;
      action.disabled = !count;
      const cell = el("td");
      cell.append(action);
      row.append(cell);
    }
    $("voteMatrix").append(row);
  }
  const conflicts = (counts.get("vote-up-negative") || 0) + (counts.get("vote-down-positive") || 0);
  const total = [...counts.values()].reduce((n, c) => n + c, 0);
  $("differences").textContent =
    `In ${fmt(conflicts)} of ${fmt(total)} accounts, the player’s vote on the game and their reaction to a particular mechanic point in opposite directions. The vote comes from Steam. The reaction is a model interpretation of a passage.`;
  const example = byKey.get("g544730-r0abaf730568148-8f4bb32d19");
  if (example && reaction(example) === "vote-up-negative") {
    $("timer").hidden = false;
    $("timer").onclick = () => {
      openLibrary({ query: example.key, source: reaction(example) });
      $("detail").scrollIntoView({ block: "start" });
      $("detail").focus({ preventScroll: true });
    };
  }
}
function screening({ flow, byGroup, costs }) {
  if (!flow) return;
  $("flow").hidden = false;
  const group = $("flowGroup"),
    source = $("flowSource");
  const channels = {
    all: "All three sources",
    review: "Steam reviews",
    announcement: "Developer updates",
    discussion: "Discussions",
  };
  const inputs = { review: "review_inputs", announcement: "news_inputs", discussion: "forum_inputs" };
  const labels = {
    sampled: "Sampled",
    proposed: "Note proposed",
    aligned: "Excerpt located",
    supported: "Meaning supported",
    fields: "Eligible fields",
    admission: "Ready for review",
    precision: "Passed both checks",
    passed: "Passed final check",
    published: "Published",
  };
  for (const [key, title] of Object.entries(names)) group.add(new Option(title, key));
  for (const [key, title] of Object.entries(channels)) {
    source.add(new Option(title, key));
    $("fieldFilters").append(new Option("New notes · " + title, "field-" + key));
  }
  function render() {
    const selected = group.value,
      channel = source.value;
    const list = games.filter((g) => selected === "all" || g.genre === selected);
    const n =
      channel === "all"
        ? Object.values(inputs).reduce((t, k) => t + sum(list, k), 0)
        : sum(list, inputs[channel]);
    const stage = flow[selected][channel];
    $("flowScope").textContent =
      `${fmt(n)} source items yielded ${pl(stage.sampled, "selected passage")}. We kept ${pl(stage.published, "note")}.`;
    const charge = selected === "all" ? costs.total : byGroup[selected];
    $("flowCost").textContent =
      `Estimated Flash cost across all three sources in this selection · CNY ${charge.toFixed(2)}. The source filter changes passage counts only.`;
    $("flowOpen").disabled = !stage.published;
    let prior = null;
    const rows = Object.entries(labels).map(([key, title]) => {
      const row = el("tr"),
        header = el("th", "", title),
        count = stage[key];
      header.scope = "row";
      header.append(bar(count, Math.max(1, stage.sampled)));
      row.append(header, el("td", "", fmt(count)), el("td", "", prior === null ? "—" : fmt(prior - count)));
      prior = count;
      return row;
    });
    $("flowRows").replaceChildren(...rows);
  }
  group.onchange = source.onchange = render;
  $("flowOpen").onclick = () =>
    openLibrary({ group: group.value === "all" ? "" : group.value, source: "field-" + source.value });
  render();
}
function budget(costs) {
  if (!costs) return;
  $("budget").hidden = false;
  $("extra").textContent =
    `A second pass through deckbuilder reviews took the number of games with at least ten player accounts from ${fmt(costs.before)} to ${fmt(costs.after)}. ` +
    `Discussions added player accounts for ${fmt(costs.added)} games with no retained Steam review in these samples.`;
  $("bill").textContent =
    `The fieldwork estimate is CNY ${costs.total.toFixed(2)} across ${fmt(costs.requests)} distinct requests. That includes CNY ${costs.incomplete.toFixed(2)} for incomplete replies.`;
  $("attribution").textContent =
    `The total also includes CNY ${costs.shared.toFixed(2)} for requests shared across samples and CNY ${costs.links.toFixed(2)} for comparing accounts and linking changes. These charges appear only in the total. Amounts are rounded for display.`;
  for (const [name, label] of Object.entries(sampleNames)) {
    const source = "sample-" + name;
    const group = costs.samples[name];
    $("sampleFilters").append(new Option(label, source));
    const b = button("sample-row", "", () => openLibrary({ source }));
    b.dataset.source = source;
    b.dataset.games = group.games;
    b.dataset.notes = group.notes;
    const title = el("span", "", label);
    title.append(el("small", "", `${fmt(group.candidates)} passages`));
    b.append(title, el("b", "", fmt(group.notes)), el("span", "", group.direct.toFixed(2)));
    b.setAttribute(
      "aria-label",
      `${label}, ${fmt(group.candidates)} passages, ${fmt(group.notes)} notes across ${fmt(group.games)} games, CNY ${group.direct.toFixed(2)}. View records.`,
    );
    $("samples").append(b);
  }
}
function strategies(caps) {
  if (!caps) return;
  $("strategies").hidden = false;
  const orders = {
    popularity: "Popularity",
    listing: "Listing match",
    yield: "First-pass yield",
    gap: "Coverage gap",
    shuffled_mean: "Shuffle mean",
  };
  const meanings = {
    newly_qualified:
      "Games reaching ten distinct review documents and three mechanic topics for the first time.",
    newly_qualified_clear:
      "Games passing the same ten-document, three-topic threshold with clear listing evidence of both deckbuilding and roguelike play.",
    first_review: "Games receiving their first retained Steam review in this field sample.",
    new_game_topics:
      "New combinations of a game and a mechanic in retained reviews. A game can contribute multiple topics.",
    retained_review_notes:
      "Additional observations from Steam reviews. More than one note can come from a single document.",
  };
  function show() {
    const values = caps[$("cap").value],
      metric = $("gain").value;
    $("goalMeaning").textContent = meanings[metric];
    const peak = Math.max(1, ...Object.keys(orders).map((k) => values[k][metric]));
    const rows = Object.entries(orders).map(([name, label]) => {
      const sample = values[name],
        value = sample[metric];
      const row = el("div", "sample-row");
      row.dataset.policy = name;
      const header = el("span", "", label);
      header.append(bar(value, peak));
      row.append(header, el("b", "", fmt(value)), el("span", "", sample.estimated_cny.toFixed(2)));
      return row;
    });
    $("orders").replaceChildren(...rows);
    const [low, high] = values.shuffled_newly_qualified_range;
    $("orderSpread").textContent =
      metric === "newly_qualified"
        ? `The 100 shuffled orders added between ${fmt(low)} and ${fmt(high)} games at this depth.`
        : "Shuffle mean is the average gain across 100 different orders.";
  }
  $("cap").onchange = $("gain").onchange = show;
  show();
}
function methods() {
  reactions();
  for (const [depth, label] of Object.entries(languageGroups)) {
    const count = games.filter(filters[depth]).length;
    $("languageFilters").append(new Option(label, depth));
    const btn = button("", "", () => openLibrary({ source: "review", depth }));
    btn.dataset.depth = depth;
    btn.disabled = !count;
    btn.append(el("span", "", label), el("b", "", fmt(count)));
    btn.setAttribute("aria-label", label + ", " + pl(count, "game"));
    $("languages").append(btn);
  }
  const q = data.quality;
  screening(q);
  budget(q.costs);
  strategies(q.expansion);
  const quality = q.test || {};
  const a = q.listing;
  step(
    "steps",
    1,
    "Find games",
    "Each Steam AppID belongs to one discovery group. Games can have several overlapping tags. A listing can lead to further research, even when it offers little evidence about play.",
  );
  step(
    "steps",
    2,
    "Sample passages",
    fmt(sum(games, "review_inputs")) +
      " Steam reviews, " +
      fmt(sum(games, "news_inputs")) +
      " update entries and " +
      fmt(sum(games, "forum_inputs")) +
      " discussion posts led to " +
      fmt(sum(games, "candidates")) +
      " candidate passages. Games received different sampling depths. The frequencies cannot estimate popularity.",
  );
  step(
    "steps",
    3,
    "Test each interpretation",
    "DeepSeek Flash proposes an English paraphrase. Separate checks test support, scope and the attached fields. An opinion about one rule stays distinct from the overall recommendation.",
  );
  step(
    "steps",
    4,
    "Keep a trail",
    fmt(sum(games, "new_notes")) +
      " new observations from these inputs reached this snapshot. The source card records a digest, a UTF-8 byte range and its limits. Earlier editions, store leads and Wikipedia have separate review histories.",
  );
  step(
    "checks",
    "A",
    "What counts as a match?",
    "A separate assistant reviewed " +
      a.selected +
      " descriptions. On " +
      a.assessable +
      " readable cases, Flash selected " +
      a.flagged_clear +
      " clear matches. The assessor agreed on " +
      a.both_clear +
      " of those and identified " +
      (a.assistant_clear - a.both_clear) +
      " more. Use this field as a starting point.",
  );
  if (q.test) {
    const pass = quality.pass || 0,
      total = pass + (quality.hold || 0);
    step(
      "checks",
      "B",
      "How reliable are the notes?",
      "After screening, a separate assistant read original passages before seeing the proposed notes. " +
        pass +
        " of " +
        total +
        " sampled notes passed every criterion. All known failures were withheld. This is a stratified sample without human labels.",
    );
  }
  if (Object.keys(q.resolution).length) {
    const verified = q.resolution.verified || 0,
      total = Object.values(q.resolution).reduce((a, b) => a + b, 0);
    step(
      "checks",
      "C",
      "Can you still find the original?",
      verified +
        " of " +
        total +
        " sampled Steam and Wikipedia sources resolved to the same text and span when checked. Later edits and unavailable pages can prevent another reader from recovering the source.",
    );
  }
  step(
    "checks",
    "D",
    "Can we say a change improved play?",
    "A review, a patch note and a successful replay answer different questions. Check whether the operation is possible in the new build. Ask real players separately about enjoyment.",
  );
  $("try").onclick = () => openLibrary({ source: "players" });
}

function openUpdate(text = "") {
  $("extraGroup").value = "";
  $("extraPolicy").value = "";
  $("extraQuery").value = text;
  $("addedPanel").hidden = false;
  $("openUpdate").setAttribute("aria-expanded", "true");
  $("openUpdate").textContent = "Close updates";
  setBatch("both");
  $("supplement").scrollIntoView({ block: "start" });
  $("extraQuery").focus({ preventScroll: true });
}

function setBatch(batch) {
  for (const btn of document.querySelectorAll("[data-batch]")) {
    btn.setAttribute("aria-pressed", String(btn.dataset.batch === batch));
  }
  $("extraPolicy").value = "";
  $("policyLabel").hidden = batch !== "first";
  $("extraScope").textContent = {
    both: "These reviews come from the same collection dates. Each title counts once across both rounds. The main library and game trials use the original selection.",
    first: "Each method selected eight games per group. We read 40 additional passages per game. Popularity uses the review count at the time of sampling.",
    second: "We returned to games below the target and varied the number of passages by the size of the gap. These counts start after round 1. This round has no comparison group.",
  }[batch];
  renderUpdate();
}

function showScores(stats, batch) {
  const outcomes = $("extraOutcome");
  outcomes.replaceChildren();
  const total = stats.union || stats;
  const target = (s) => `${fmt(s.qualifies)} of ${fmt(s.games)} games reached the target`;
  const methods = batch === "first";
  const values = methods ? [
    ["gap", "Closest to target", target(stats.gap), stats.gap],
    ["popularity", "Most popular", target(stats.popularity), stats.popularity],
  ] : [
    ["coverage", "Ten reviews · three topics", target(total), total],
    ["screen", "Independent assistant review", `${fmt(total.reviews)} of ${fmt(total.proposed)} kept`, null],
  ];
  for (const [key, label, headline, details] of values) {
    const entry = el("div", "");
    entry.dataset.policy = key;
    entry.append(
      el("b", "", label),
      el("strong", "", headline),
      el("p", "fine", details
        ? `${pl(details.reviews, "review")} · ${pl(details.new_topics, "new game and topic pair")} · CNY ${details.estimated_cny.toFixed(2)}`
        : `${pl(total.passages, "passage")} screened. Each retained note comes from a distinct review text for its game.`),
    );
    outcomes.append(entry);
  }
  const summary = {
    first: `The methods shared ${pl(stats.overlap || 0, "game")}. An AI reviewer retained ${fmt(total.reviews)} of ${fmt(total.proposed)} candidates. Estimated API cost for ${fmt(total.passages)} passages · CNY ${total.estimated_cny.toFixed(2)}.`,
    second: "A title with zero new reviews had no surviving candidate in this round.",
    both: `We sampled ${pl(stats.overlap || 0, "game")} twice. The second round used previously unread passages.`,
  };
  $("extraStats").textContent = summary[batch] + " Figures cover the selected group. Filters below the group level narrow the list only.";
}

function renderUpdate() {
  const batch = document.querySelector('[data-batch][aria-pressed="true"]').dataset.batch;
  const extra = data.additions[batch];
  const group = $("extraGroup").value;
  const stats = group ? extra.groups[group] : extra.all;
  const selection = $("extraPolicy").value;
  const terms = clean($("extraQuery").value).split(/\s+/).filter(Boolean);
  showScores(stats, batch);
  $("extraHash").textContent = (batch === "first" ? "After round 1" : "After both rounds") + " · SHA-256 · " + extra.revision;
  const list = $("extraGames");
  list.replaceChildren();
  let count = 0;
  for (const row of extra.cases) {
    const g = byApp.get(row.app);
    if (group && group !== g.genre) continue;
    const gap = extra.assigned?.gap[g.genre].includes(row.app);
    const popular = extra.assigned?.popularity[g.genre].includes(row.app);
    if (
      (selection === "gap" && !gap) ||
      (selection === "popularity" && !popular) ||
      (selection === "overlap" && !(gap && popular))
    ) continue;
    const rest = terms.filter((t) => !g.terms.includes(t));
    const matches = (g.extra || []).filter(
      (r) => (batch === "both" || r.batch === batch) && rest.every((t) => r.search.includes(t)),
    );
    if (!matches.length && (row.reviews || rest.length)) continue;
    count += matches.length;
    const method = gap && popular ? "Both methods" : gap ? "Closest to target" : "Most popular";
    const label = batch === "first" ? `${method} · ` : "";
    const description = el(
      "p",
      "fine",
      `${names[g.genre]} · ${label}${row.before} → ${row.before + row.reviews} reviews · ${row.topics} → ${row.topics + row.new_topics} topics`,
    );
    const node = fold(`${g.title} · +${fmt(row.reviews)}`, description);
    node.dataset.app = row.app;
    node.dataset.qualified = row.qualifies;
    node.querySelector("summary").append(el("span", "fine", row.qualifies ? "Target reached" : "Below target"));
    node.addEventListener("toggle", () => {
      if (!node.open || node.querySelector("button")) return;
      if (!matches.length) node.append(el("p", "fine", "No additional review passed all checks in this sample."));
      node.append(button("text", "See original records →", () => openLibrary({ query: String(g.app) })));
      for (const match of matches) node.append(note(match));
    });
    list.append(node);
  }
  const n = list.children.length;
  if (n === 1) list.firstElementChild.open = true;
  $("extraFound").textContent = n
    ? `${pl(count, "matching review")} across ${pl(n, "sampled game")}`
    : "No additional reviews match. Try a title, AppID or fewer words.";
}

function supplement() {
  const extra = data.additions;
  if (!extra) return;
  const total = extra.both.all;
  $("supplement").hidden = false;
  $("updateIntro").textContent =
    `Across two rounds we revisited ${fmt(total.games)} games. ${fmt(total.qualifies)} reached ten distinct Steam reviews covering at least three design topics. Explore the additions or compare two ways of picking games in round 1.`;
  const action = `Explore ${fmt(total.reviews)} more reviews`;
  $("openUpdate").textContent = action;
  $("openUpdate").onclick = () => {
    if ($("addedPanel").hidden) return openUpdate();
    $("addedPanel").hidden = true;
    $("openUpdate").setAttribute("aria-expanded", "false");
    $("openUpdate").textContent = action;
  };
  for (const key of Object.keys(extra.both.groups)) $("extraGroup").add(new Option(names[key], key));
  for (const row of extra.evidence) {
    const g = byApp.get(row.app);
    g.extra ??= [];
    row.search = clean(
      [row.key, row.statement, row.experience?.mechanic, ...row.topics.map((k) => data.topics[k])].join(" "),
    );
    g.extra.push(row);
  }
  for (const btn of document.querySelectorAll("[data-batch]")) {
    const sample = btn.dataset.batch;
    extra[sample].cases.sort(
      (a, b) =>
        Number(b.qualifies) - Number(a.qualifies) ||
        b.reviews - a.reviews ||
        order.compare(byApp.get(a.app).title, byApp.get(b.app).title),
    );
    btn.onclick = () => setBatch(sample);
  }
  $("extraGroup").onchange = $("extraPolicy").onchange = $("extraQuery").oninput = renderUpdate;
  $("clearExtra").onclick = () => {
    $("extraGroup").value = "";
    $("extraPolicy").value = "";
    $("extraQuery").value = "";
    renderUpdate();
  };
}

async function start() {
  const payload = $("payload");
  const raw = atob(payload.textContent.trim());
  payload.remove();
  const bytes = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i);
  const content = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
  index(await new Response(content).json());
  overview();
  supplement();
  mechanics();
  methods();
  library();
  $("revision").textContent = `Dataset SHA-256 · ${data.revision}`;
  $("revision").dataset.revision = data.revision;
  for (const btn of document.querySelectorAll("[data-page]")) {
    btn.onclick = () => {
      const id = btn.dataset.page;
      if (id === "library" && rendered === 0) search();
      showPage(id);
    };
  }
  $("preview").hidden = !data.quality.preview;
  $("coverage").hidden = false;
  $("loading").remove();
}
start().catch((error) => {
  console.error(error);
  $("loading").textContent =
    "Unable to open the snapshot. Use a recent browser with gzip stream support and a complete explorer file.";
});
