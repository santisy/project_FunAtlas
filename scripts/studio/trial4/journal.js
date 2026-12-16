/* A and B have their own chronology and scroll position. Every text field, including
   public model replies, is rendered as data. No generated HTML or code executes. */
const SkyJournal = (() => {
  const {element: el, position, table} = SkyPost;
  const paragraph = text => el("p", text, "copy");
  const number = n => n.toLocaleString("en-US");
  const time = iso => iso.slice(11, 19) + " UTC";
  const sequence = path => [...path].map(i => +i + 1).join(" → ");
  const chip = text => el("span", text, "chip");
  function button(text, click, style = "") {
    const control = el("button", text, style);
    control.type = "button";
    control.onclick = click;
    return control;
  }
  function fold(label, value) {
    const section = el("details");
    section.append(el("summary", label));
    if (value instanceof Node) section.append(value);
    else if (typeof value === "string") section.append(paragraph(value));
    else section.append(el("pre", JSON.stringify(value, null, 2)));
    return section;
  }
  function block(heading, caption = "", style = "") {
    const item = el("section", "", "entry " + style);
    if (caption) item.append(el("small", caption, "kicker"));
    if (heading) item.append(el("h4", heading));
    return item;
  }
  function note(heading, value) {
    const text = paragraph(value);
    text.prepend(el("strong", heading + "  "));
    return text;
  }
  function memo(text) {
    // Only recognize plain rectangular tables. Every cell remains text.
    const body = el("div", "", "maker-note");
    const simple = text.replace(/^#{1,5}\s+/gm, "").replace(/\*\*|__|`/g, "")
      .replace(/pick[1-3](?:,\s*pick[1-3]){5}/g, row => row.match(/[1-3]/g).join(" → "));
    for (const part of simple.trim().split(/\n\s*\n/)) {
      const rows = part.split("\n").map(row => row.trim().split("|").slice(1,-1).map(c => c.trim()));
      const n = rows[0].length;
      if (n >= 2 && rows.length > 2 && rows.every(row => row.length === n) &&
          rows[1].every(cell => /^:?-{3,}:?$/.test(cell))) {
        const grid = el("table");
        for (const [i, row] of rows.entries()) {
          if (i === 1) continue;
          const line = el("tr");
          for (const value of row) line.append(el(i ? "td" : "th", value));
          grid.append(line);
        }
        body.append(grid);
      } else body.append(paragraph(part));
    }
    return body;
  }
  function result(r, label) {
    const card = el("div", "", "route-example");
    card.append(el("b", label + " · " + (r.km >= 22 ? "Delivered" : "Short") +
        " · " + r.km + " km · " + r.fuel + " fuel"),
      el("span", r.sequence.join(" → ")));
    return card;
  }
  function difference(chart, diff, seed = 733) {
    const step = diff.firstDifference;
    const card = el("div", "", "difference");
    if (step === null) {
      card.append(el("b", "Matching counters"), el("span",
        "Distance and fuel match at every step on this route."));
      return card;
    }
    const read = table(chart);
    const path = diff.path.slice(0, step);
    const before = position(read, seed, path.slice(0, -1));
    const after = position(read, seed, path);
    const name = before.hand[path.at(-1)].name;
    card.append(el("b", "First counter difference on this route · Step " + step + " · " + name),
      el("span", before.km + " → " + after.km + " km · " +
        before.fuel + " → " + after.fuel + " fuel"));
    return card;
  }
  function exampleSteps(chart, path, seed) {
    const read = table(chart);
    const group = el("div");
    group.append(el("p", "Count cards from the left. The third choice adds a card for free.", "aside"));
    for (const [i, index] of [...path].entries()) {
      const before = position(read, seed, path.slice(0,i));
      const after = position(read, seed, path.slice(0,i+1));
      const row = el("div", "", "route-example");
      row.append(el("b", "Step " + (i + 1) + " · Card " + (+index + 1) + " · " + before.hand[index].name),
        el("span", before.hand[index].note), el("span", before.km + " → " + after.km + " km · " +
          before.fuel + " → " + after.fuel + " fuel"));
      group.append(row);
    }
    return fold("Trace the six choices", group);
  }
  function sharedReplay(trial) {
    // Use the displayed A/B ordering, even when it reverses the archived slot order.
    const labels = ["Test A", "Test B"];
    const charts = trial.sides.map(side => side.final.chart);
    const routes = [{label:"Example", path:trial.study.comparison.path, seed:733}];
    trial.games.forEach(({completed}, i) => {
      const path = completed[trial.seed];
      if (path) routes.push({label:"Your " + labels[i] + " buttons", path, seed:trial.seed, slot:i});
    });
    const preferred = {A:0, B:1}[trial.vote.choice] ?? trial.slot;
    const initial = routes.find(r => r.slot === preferred) ?? routes[1] ?? routes[0];
    const exclusive = seed => {
      const [a,b] = charts.map(c => c.skies[seed]);
      const wins = [[], []];
      for (const p of Object.keys(a).sort()) {
        if (p.length !== 6 || (a[p].km >= 22) === (b[p].km >= 22)) continue;
        wins[a[p].km >= 22 ? 0 : 1].push(p);
      }
      return wins;
    };
    const counts = {733:exclusive(733)};
    if (trial.seed !== 733) counts[trial.seed] = exclusive(trial.seed);
    counts[trial.seed].forEach((paths, i) => {
      if (paths.length) routes.push({
        label:"Only " + labels[i] + " delivers", path:paths[0], seed:trial.seed
      });
    });
    const viewers = [];
    function refresh({path, seed, label}) {
      const [a,b] = charts.map(c => c.skies[seed]);
      let firstDifference = null;
      for (let n = 1; n <= path.length; n++) {
        const k = path.slice(0,n);
        if (a[k].km !== b[k].km || a[k].fuel !== b[k].fuel) {
          firstDifference = n;
          break;
        }
      }
      for (const {i, choose, display} of viewers) {
        choose.value = label;
        const chart = charts[i], read = table(chart);
        const names = [...path].map((key, n) => read(seed,path.slice(0,n)).cards[key].name);
        const run = result({...read(seed, path), sequence:names}, labels[i]);
        const [onlyA, onlyB] = counts[seed].map(r => r.length);
        display.replaceChildren(
          el("p", sequence(path), "button-path"), run,
          difference(chart, {firstDifference, path}, seed),
          el("p", "Of 486 routes, A wins " + onlyA + " that B misses. B wins " +
            onlyB + " that A misses. These counts cannot predict human win rates.", "aside"),
          exampleSteps(chart, path, seed)
        );
      }
    }
    return side => {
      const i = trial.sides.indexOf(side);
      const section = block("Replay the same buttons in A and B", "Final games");
      const choose = el("select", "", "route-picker");
      choose.setAttribute("aria-label", "Route for both tests, selected from " + labels[i]);
      for (const route of routes) {
        choose.append(new Option(route.label + " · Weather " + route.seed, route.label));
      }
      const display = el("div", "", "same-route");
      display.setAttribute("aria-live", "polite");
      viewers.push({i, choose, display});
      choose.onchange = () => refresh(routes[choose.selectedIndex]);
      section.append(choose, el("p", trial.study.key === "revision" ?
        "Count from the left. Both games keep the same cards in the same places." :
        "Count from the left. The same buttons can play different cards.", "aside"),
        display, otherCard(trial, side));
      refresh(initial);
      return section;
    };
  }
  function otherCard(trial, side) {
    const {seed} = trial;
    const read = table(side.final.chart);
    const routes = side.alternatives[seed];
    const pairs = Object.keys(routes).filter(p => p[2] === "0").sort();
    const wins = p => read(seed, p).km >= 22;
    const changed = pairs.filter(p => wins(p) !== wins(routes[p]));
    const current = trial.games[trial.sides.indexOf(side)].completed[seed];
    const personal = Boolean(current);
    const path = personal ? current : changed[0] || pairs[0] || "000000";
    const alternative = routes[path];
    const opening = read(seed, path.slice(0, 2));
    const chosen = opening.cards[path[2]].name;
    const other = opening.cards[1 - Number(path[2])].name;
    const body = el("div");
    const show = p => {
      const {km, fuel} = read(seed, p);
      const sequence = [...p].map((button, i) => read(seed, p.slice(0, i)).cards[button].name);
      return result({km, fuel, sequence: sequence.slice(3)}, sequence[2]);
    };
    body.append(paragraph("After flight two · " + opening.km + " km · " + opening.fuel +
      " fuel · Weather " + seed));
    if (alternative) {
      body.append(paragraph("Keep the first two flights. Each time the plan plays " + chosen +
        ", play " + other + " instead. Keep all other card names in order."),
        show(path), show(alternative),
        paragraph(wins(path) === wins(alternative) ?
          "The delivery result stays the same." : "Changing the free card changes the delivery result."));
    } else {
      body.append(show(path), paragraph("The other offer was " + other +
        ". A later card is missing on that route, so the same plan cannot be replayed."));
    }
    body.append(el("p", "Across all nine openings, " + pairs.length +
      " of 243 plans could be matched by card name and use of the free card. " +
      changed.length + " changed the delivery result. Card effects can vary.", "aside"));
    const section = fold(personal ? "Your last flight plan · What if you took " + other + "?" :
      "Example route · Compare the free cards", body);
    section.className = "draft-replay";
    return section;
  }
  function highlights(box, trial, side, policy, replay) {
    const {draft, final, delta} = side;
    const match = replay(side);
    const change = block("What the maker decided", "Maker's final note");
    change.append(memo(final.summary), fold("Original final note", final.summary));
    const observed = block("First pass versus final", "Checked from the rules · Weather 733");
    observed.append(el("p", sequence(delta.path), "button-path"), result(delta.left, "First pass"),
      result(delta.right, "Final"),
      paragraph(delta.changedEndings + " of 486 sequences changed from win to loss or vice versa."));
    if (delta.changed) {
      const detail = el("div");
      detail.append(el("b", "First pass"), difference(draft.chart, delta),
        el("b", "Final"), difference(final.chart, delta));
      observed.append(fold("Where the counters first differ on this route", detail));
    } else observed.append(difference(final.chart, delta));
    const first = block("Initial design decision", "First pass");
    first.append(memo(draft.summary), fold("Original first note", draft.summary));
    box.append(match, change, citedExchange(side), observed, first);
    if (trial.vote.notes) box.append(fold("Your note", trial.vote.notes));
  }

  function citedExchange(side) {
    const entry = block("Advice available to the maker", "Recorded access", "advice");
    if (!side.meta.funatlas) {
      entry.append(paragraph("This maker had no FunAtlas access or draft report."));
      return entry;
    }
    const cited = side.calls.filter(row => row.success && row.tool === "consult_design" &&
      row.reply.structuredContent.sources?.length).at(-1);
    if (!cited) {
      entry.append(paragraph("No design consultation cited a game record. See Dialogue for the full log."));
      return entry;
    }
    entry.append(chip("Last cited consultation · " + (cited.pass === "final" ? "Second pass" : "First pass") +
        " · " + time(cited.time)), el("p", cited.arguments.question, "question"),
      el("b", "FunAtlas · DeepSeek Flash", "reply"), hypothesis(cited.reply.structuredContent),
      el("p", "The log shows what the maker received. It cannot establish why the maker chose a rule. " +
        "See Dialogue for every exchange.", "aside"));
    return entry;
  }

  function attribution(wiki) {
    // The verified revision IDs are the only dynamic parts of these links.
    const group = el("div", "", "credit");
    group.append(el("small", wiki.credit + " " + wiki.changes));
    const links = el("div");
    for (const [name, href] of [
      ["Article", "https://en.wikipedia.org/w/index.php?oldid=" + Number(wiki.revision)],
      ["Contributors", "https://en.wikipedia.org/w/index.php?curid=" + Number(wiki.pageid) + "&action=history"],
      ["CC BY-SA 4.0", "https://creativecommons.org/licenses/by-sa/4.0/"]
    ]) {
      const link = el("a", name);
      link.href = href;
      link.target = "_blank";
      link.rel = "noopener noreferrer nofollow";
      links.append(link);
    }
    group.append(links);
    return group;
  }
  function citation(source, reference, origin) {
    const card = el("div", "", "citation");
    card.append(el("b", source.game + " · " + (source.source || source.kind)),
      paragraph(source.statement), el("small", source.limit));
    if (reference) card.append(note("Question to test", reference.connection));
    const wiki = source.wiki || origin?.wiki;
    if (wiki) card.append(attribution(wiki));
    card.append(el("code", source.key));
    return card;
  }
  function changePair(item) {
    const group = el("div", "", "change-pair");
    const date = iso => iso.slice(0, 10) + " · " + time(iso);
    const earlier = item.review_timing === "earlier";
    const review = citation(item.review);
    review.prepend(el("small", "Player review · " + date(item.review.recorded), "kicker"));
    if (item.review.edited && item.review.edited !== item.review.recorded)
      review.append(el("small", "Edited " + date(item.review.edited)));
    const update = citation(item.change);
    update.prepend(el("small", "Developer announcement · " + date(item.change.recorded), "kicker"));
    const days = Math.floor(item.gap_seconds / 86400);
    const gap = days ? days + (days === 1 ? " day" : " days") : "Less than a day";
    group.append(el("h4", item.game + " · " + item.mechanic),
      chip(item.relation === "same_operation" ? "Same operation" : "Related obstacle"),
      el("p", gap + " apart · The review was posted " +
        (earlier ? "before" : "after") + " the announcement.", "aside"),
      ...(earlier ? [review, update] : [update, review]));
    return group;
  }
  function hypothesis(body) {
    const group = el("div");
    group.append(paragraph(body.answer));
    if (body.revision) group.append(note("Updated view", body.revision));
    const checks = (body.receipts || []).filter(r => r.stage === "feasibility");
    const problems = checks.filter(r => r.discarded).map(r => r.discarded.problem);
    if (problems.length) group.append(note(checks.at(-1).discarded ?
      "Unresolved constraint" : "Why the draft changed", problems.join(" ")));
    if (body.mechanism) group.append(note("Other explanation", body.mechanism.alternative));
    if (body.contrast) {
      const c = body.contrast;
      const rival = el("div");
      for (const [title, value] of [["Assumption", c.assumption],["Keep fixed", c.hold_fixed],
        ["Prediction", c.prediction],["Other prediction", c.rival_prediction]]) rival.append(note(title, value));
      group.append(fold("How to tell the explanations apart", rival));
    }
    if (body.experiment) {
      const plan = el("div");
      for (const [label, key] of [["Change","change"],["Observe","observe"],["Reconsider","reconsider"]])
        plan.append(note(label, body.experiment[key]));
      group.append(fold("Suggested test", plan));
    }
    if (body.question) group.append(note("Follow-up", body.question));
    if (body.sources?.length) {
      const refs = el("div");
      for (const source of body.sources)
        refs.append(citation(source, body.references.find(r => r.key === source.key),
          body.grounding?.origins?.find(r => r.key === source.key)));
      group.append(fold("Cited evidence · " + body.sources.map(s => s.game).join(" / "), refs));
    } else if (body.grounding) {
      group.append(el("p", body.grounding.status === "no_candidates" ?
        "No evidence in the requested scope. This is a coverage gap." :
        "The response cites no game record. Treat the suggestion as a hypothesis.", "aside"));
    }
    return group;
  }

  const titles = {
    consult_design: "Design consultation", find_examples: "Search the library",
    inspect_evidence: "Check source records", playtest_report: "Open the playtest",
    compare_player_views: "Compare individual reactions", browse_games: "Browse games",
    inspect_change_context: "Compare review and update dates",
    compare_openings: "Compare opening hands", trace_turn: "Check a turn",
    analyze_refresh: "Compare refreshes", bound_observation: "Check an inference"
  };
  function exchange(row, index, review) {
    const body = row.reply?.structuredContent, args = row.arguments;
    const line = (index + 1) + " · " + time(row.time) + " · " + row.tool;
    const card = block(titles[row.tool] || row.tool, line, "call");
    if (!row.success) {
      card.classList.add("miss");
      const reason = row.reply?.content?.find(r => r.type === "text")?.text;
      card.append(chip("Request rejected"));
      if (review && reason) card.append(fold("Service error", reason));
      else card.append(paragraph(reason || "No usable response reached the maker."));
    } else if (row.tool === "consult_design") {
      if (body.status === "clarify") card.append(chip("Clarification requested"));
      card.append(el("p", args.question, "question"));
      if (args.observation) card.append(note("Observed", args.observation));
      if (args.brief) card.append(fold("Constraints given to FunAtlas", args.brief));
      card.append(el("b", "FunAtlas · DeepSeek Flash", "reply"), hypothesis(body));
    } else if (row.tool === "inspect_evidence") {
      for (const source of body.records) card.append(citation(source));
    } else if (row.tool === "find_examples") {
      card.append(el("p", args.filters?.query || "Filtered search", "question"));
      const count = body.results.length, leads = body.related.length;
      if (!count) card.append(paragraph("No direct evidence in this scope. " +
        (leads ? "Related records below use different conditions." : "This lookup returned no leads.")));
      if (count) card.append(paragraph(count + " retrieved · " + body.match + " search"));
      const hits = el("div");
      for (const source of body.results) hits.append(citation(source));
      for (const item of body.related) hits.append(note("Related", item.differs.join(". ")),
        citation(item.citation));
      if (count || leads) card.append(fold("View returned records", hits));
    } else if (row.tool === "compare_player_views") {
      card.append(paragraph("Two individuals may have played different builds. These accounts cannot estimate how common either reaction is."));
      for (const item of body.comparisons) {
        card.append(el("h4", item.game + " · " + item.mechanic),
          citation(item.positive), citation(item.negative));
      }
      if (!body.comparisons.length) card.append(paragraph("No contrasting pair in this scope."));
    } else if (row.tool === "inspect_change_context") {
      card.append(paragraph(body.scope));
      if (body.links.length) {
        card.append(el("p", "Publication dates cannot tell us which build someone played or " +
          "whether an update helped. The original response includes both source locators.", "aside"));
        for (const item of body.links) card.append(changePair(item));
      } else {
        card.append(paragraph(body.total ? "No more pairs on this page." :
          "No dated review and announcement matched these filters."));
      }
    } else if (row.tool === "playtest_report") {
      if (body.status === "complete") {
        card.append(paragraph(body.observations), el("b", "Model suggestion · unverified", "reply"),
          hypothesis(body.feedback));
      } else card.append(paragraph("The draft had not been delivered yet."));
    } else {
      card.append(fold("Result", body));
    }
    if (review) {
      const panel = el("aside", "", "post-run");
      panel.append(el("small", "Post-run review · Not shown to the maker"),
        el("b", review.title), paragraph(review.note));
      card.append(panel);
    }
    card.append(fold("Original request and response", row));
    return card;
  }
  function dialogue(box, trial, side) {
    const links = el("div", "", "note-links");
    const index = fold("Post-run review · Check the replies", links);
    index.className = "review-index";
    if (!side.meta.funatlas) {
      const info = block("Independent maker", "No FunAtlas access");
      info.append(paragraph("No design service or draft report was available. This maker had the same two prompts, artwork, test tools and limits. The final flight check ran after submission."));
      box.append(info);
    }
    for (const phase of ["draft", "final"]) {
      const active = side[phase], heading = phase === "draft" ? "First pass" : "Revision";
      box.append(el("h4", heading, "section-label"));
      const entries = [
        ...side.calls.filter(r => r.pass === phase),
        ...active.previews
      ].sort((a,b) => a.time.localeCompare(b.time));
      for (const row of entries) {
        if (row.tool === "preview_game") {
          const {width, height, actions = []} = row.arguments;
          const label = "Browser preview · " + width + " × " + height;
          const text = [time(row.time), row.status, actions.join(" → ") || "Opening hand"].join(" · ");
          box.append(fold(label, text));
        } else {
          const number = side.calls.indexOf(row);
          const review = side.postRun?.[row.reply_sha256];
          const card = exchange(row, number, review);
          box.append(card);
          if (review) {
            const jump = button("Call " + (number + 1) + " · " + review.title, () => {
              const target = card.querySelector(".post-run");
              target.tabIndex = -1;
              target.focus({preventScroll:true});
              target.scrollIntoView({block:"center"});
            });
            links.append(jump);
          }
        }
      }
      const decision = block("Public maker note", time(active.receipt.ended));
      decision.append(memo(active.summary));
      box.append(decision);
    }
    if (links.childElementCount) box.prepend(index);
  }

  function walkthrough(report, chart) {
    const read = table(chart), step = report.decision.step;
    const pane = el("div", "", "trail-review");
    const browse = el("div", "", "step-list");
    browse.setAttribute("aria-label", "Choose a move");
    const current = el("div");
    const path = report.moves.map(m => Number(m.action.slice(4)) - 1).join("");
    function show(index) {
      const before = position(read, report.seed, path.slice(0,index));
      const after = position(read, report.seed, path.slice(0,index+1));
      const move = report.moves[index];
      [...browse.children].forEach((b,i) => b.setAttribute("aria-pressed", String(i === index)));
      current.replaceChildren(el("h4", "Step " + (index + 1) + (index === step - 1 ? " · Decision checked" : "")),
        paragraph(before.summary.replace(/\b1 flights left\b/, "1 flight left")),
        note("Intended", move.goal), note("Clicked", move.label),
        el("p", "After · " + after.km + " km, " + after.fuel + " fuel, " +
        (after.left === 1 ? "1 flight left" : after.left ? after.left + " flights left" : after.phase), "after"));
      const choices = el("div");
      for (const c of before.hand) choices.append(paragraph(c.label));
      current.append(fold("All legal choices here", choices));
    }
    for (let i = 0; i < report.clicks; i++)
      browse.append(button(i + 1, () => show(i), i === step - 1 ? "focus-step" : ""));
    show(step - 1);
    pane.append(browse, current);
    return pane;
  }

  const reasons = {
    first_lost_chance: "This was the first action that left no winning continuation.",
    won_with_losing_alternative: "The pilot won. This was the first move with an alternative that ruled out a win.",
    different_continuations: "This was the first move where choices left different numbers of winning continuations.",
    upgrade_comparison: "The check compares the two cards offered after flight two."
  };
  function flights(box, trial, side) {
    for (const phase of ["draft", "final"]) {
      const {pilot, chart} = side[phase];
      if (!pilot) {
        const info = block("No draft report", "First pass");
        info.append(paragraph("The independent maker revised the draft using its own tests."));
        box.append(info);
        continue;
      }
      const {report, feedback} = pilot;
      const d = report.decision;
      const intro = phase === "draft" ? "Seen by this maker before revision" : "Recorded after both final submissions";
      const card = block((phase === "draft" ? "Draft" : "Final") + " · Pilot " + report.outcome, intro);
      card.append(paragraph("DeepSeek Flash chose six visible controls. Chromium clicked and replayed each move."),
        walkthrough(report, chart));
      const facts = block("Step " + d.step + " · Every option checked", "Measured result");
      facts.append(paragraph(reasons[d.reason]));
      for (const c of d.choices) {
        const choice = el("div", "", "citation");
        choice.append(el("b", c.name + (d.played === c.action ? " · Chosen" : "")),
          paragraph(c.km + " km, " + c.fuel + " fuel · " + c.winning + " of " + c.endings + " endings win."));
        if (c.witness) choice.append(el("small", "Win replayed · " + sequence(c.witness)));
        facts.append(choice);
      }
      facts.append(el("p", "No rejected click in these checks. Possible endings count button sequences. Human preferences remain unknown.", "aside"));
      const advice = block(feedback.status === "withheld" ? "Conflicting claim withheld" :
        "What to test with people", "Model interpretation · unverified");
      advice.append(hypothesis(feedback), fold("Original playtest record", report));
      box.append(card, facts, advice);
    }
  }

  function consumption(receipts) {
    const total = (key, nested) => number(receipts.reduce((n,r) => n + (r[key] ?? r.usage[nested]), 0));
    return receipts.length + " API completions · " + total("prompt_tokens", "prompt_tokens") +
      " input tokens · " + total("cache_hits", "prompt_cache_hit_tokens") + " cached · " +
      total("completion_tokens","completion_tokens") + " generated";
  }
  function evidence(box, {study}, side, policy) {
    const p = study.protocol, config = p.common;
    const brief = block("Original prompts", "Identical within this comparison");
    const art = el("div", "", "art-preview");
    for (const name of ["scene","ship","cards"]) art.append(el("div", "", "ref-" + name));
    brief.append(art, fold("First pass · Full prompt", study.brief),
      fold("Revision · Full prompt", study.review), fold("Shared file hashes", p.materials),
      fold("What the comparison can tell us", "One maker had access to research, design advice and a draft playtest. " +
        "The comparison cannot isolate the effect of each tool. The interface hides the maker labels until voting. " +
        "The page source contains both records, so blinding depends on participants leaving it closed."));
    const checks = block(config.model + " · " + config.reasoningEffort, "Native Codex CLI " + config.cli);
    const limits = config.limits;
    checks.append(paragraph("Fresh isolated session. No earlier threads or turns. " +
      (limits.seconds / 60) + " minutes per pass, " + number(limits.output_tokens) +
      " output tokens and " + limits.command_calls + " commands across both passes."));
    for (const [i, active] of [side.draft, side.final].entries()) {
      const receipt = active.receipt;
      checks.append(note(i ? "Revision" : "First pass", time(receipt.submitted) + " · " +
        Math.round(receipt.seconds) + " s · " + active.previews.length + " previews"),
        fold(i ? "Cumulative final receipt" : "First receipt", receipt));
    }
    checks.append(fold("Full comparison protocol", p));
    const billing = block("DeepSeek Flash", "Recorded usage");
    const design = side.calls.filter(r => r.tool === "consult_design" && r.success)
      .flatMap(r => r.reply.structuredContent.receipts);
    billing.append(note("Design dialogue", design.length ? consumption(design) : "No access"));
    for (const [i, active] of [side.draft, side.final].entries()) {
      if (!active.pilot) continue;
      const pilot = active.pilot;
      billing.append(note(i ? "Final flight" : "Draft flight", consumption(pilot.usage)),
        note("Critique", consumption(pilot.report.critique.receipts)));
    }
    billing.append(fold("Same pilot policy for every recorded run", policy));
    const facts = side.final.proof.routes[733];
    const paths = block("Final rule checks", "Five flights · One card pick");
    paths.append(paragraph(facts.states + " states checked per weather variant. In the first weather, " +
      facts.won + " of " + facts.terminal + " sequences win. " +
      facts.upgradePositionsWithChangedEnding + " of 9 opening pairs can end differently after a different free pick and the same later button presses. A button can play a different card."),
      fold("First rule check", side.draft.proof), fold("Final rule check", side.final.proof));
    box.append(brief, checks, billing, paths);
  }

  function journal(content, trial, policy) {
    const toolbar = el("div", "", "chapters");
    const mobile = el("div", "", "small-toggle");
    const readers = el("div", "", "columns");
    const halves = trial.sides.map((side, i) => {
      const container = el("article"), label = i ? "Test B" : "Test A";
      container.setAttribute("aria-label", label);
      const top = el("div", "", "column-title");
      const type = side.meta.funatlas ? "With FunAtlas" : "Independent";
      const consultations = side.calls.filter(r => r.tool === "consult_design" && r.success);
      const errors = side.calls.length - side.meta.successfulCalls;
      const access = side.meta.funatlas ? consultations.length +
        (consultations.length === 1 ? " consultation" : " consultations") +
        " · 1 draft report" + (errors ? " · " + errors + " failed " + (errors === 1 ? "call" : "calls") : "") :
        "No design service or draft report";
      top.append(el("h3", label + " · " + type), el("span", access));
      const scroll = el("div", "", "reading");
      scroll.tabIndex = 0;
      container.append(top, scroll);
      readers.append(container);
      mobile.append(button(label, () => select(i)));
      return {scroll, side};
    });
    const chapters = [
      ["Decisions", highlights], ["Dialogue", dialogue], ["Playtests", flights], ["Proof & prompts", evidence]
    ];
    function select(i) {
      readers.dataset.selected = i;
      [...mobile.children].forEach((b,n) => b.setAttribute("aria-pressed", String(n === i)));
    }
    function show(i) {
      [...toolbar.children].forEach((b,n) => b.setAttribute("aria-pressed", String(n === i)));
      const replay = i === 0 ? sharedReplay(trial) : null;
      for (const {scroll, side} of halves) {
        scroll.replaceChildren();
        chapters[i][1](scroll, trial, side, policy, replay);
        scroll.scrollTop = 0;
      }
    }
    chapters.forEach(([name],i) => toolbar.append(button(name, () => show(i))));
    content.append(toolbar, mobile, readers);
    select(0);
    show(0);
  }
  return {button, journal};
})();
