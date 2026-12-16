/* Independent random labels per comparison. Only the shared renderer can apply a move. */
(() => {
  const {game, set, table, element, $} = SkyPost;
  const {button, journal} = SkyJournal;
  const data = JSON.parse($("data").textContent);
  const {online} = data;
  const local = (online ? "server/" : "offline/") + data.studies.map(s => s.id).join("/");
  const label = slot => slot ? "Test B" : "Test A";
  const modal = $("modal");
  const stored = key => SkyBallot.read("sessionStorage", local + "/" + key);
  const record = (key, value) => SkyBallot.write("sessionStorage", local + "/" + key, value);

  function restore(study) {
    const past = stored(study.key) || {};
    const vote = SkyBallot.valid(past.vote, study.id) ? past.vote : null;
    const assignment = vote ? vote.assignment :
      [0,1].includes(past.assignment) ? past.assignment : SkyBallot.randomBit();
    const sides = [study.sides[assignment], study.sides[1 - assignment]];
    const seed = vote && past.seed === 1991 ? 1991 : 733;
    const games = sides.map((side, i) => {
      const saved = past.games?.[i] || {};
      const active = game(table(side.final.chart), seed, saved.learned === true);
      if (active.learned && typeof saved.path === "string" &&
          Object.hasOwn(side.final.chart.skies[seed], saved.path)) active.path = saved.path;
      active.completed = {};
      for (const weather of [733, 1991]) {
        const path = saved.completed?.[weather];
        if (active.learned && typeof path === "string" && path.length === 6 &&
            Object.hasOwn(side.final.chart.skies[weather], path)) active.completed[weather] = path;
      }
      if (active.path.length === 6) active.completed[seed] = active.path;
      active.done = active.path.length === 6 || saved.done === true;
      return active;
    });
    const receipt = vote && /^[a-f0-9]{16}$/.test(past.receipt) ? past.receipt : null;
    return {study, sides, games, assignment, seed, vote, receipt, slot: past.slot === 1 ? 1 : 0};
  }

  const trials = data.studies.map(restore);
  let current = trials[stored("selected") === 1 ? 1 : 0];
  const other = () => trials.find(t => t !== current);
  const ready = () => current.games.every(g => g.done);
  const shortcut = i => (current.games[i].path ? "Resume " : "Play ") + label(i);
  const save = trial => {
    const {assignment, seed, slot, vote, receipt} = trial;
    const games = trial.games.map(({path, learned, done, completed}) => ({path, learned, done, completed}));
    trial.persistent = record(trial.study.key, {assignment, seed, slot, games, vote, receipt});
  };
  function status(trial) {
    if (!online) return trial.persistent ? "Saved in this tab · Offline" : "Offline · Download to keep";
    if (trial.receipt) return "Saved · Receipt " + trial.receipt;
    return trial.retrying ? "Awaiting confirmation · Retrying automatically" : "Saving your vote…";
  }
  const enqueue = online ? SkyBallot.transport(trials, trial => {
    save(trial);
    if (trial === current && $("delivery-status")) $("delivery-status").textContent = status(trial);
  }) : null;

  function update(active) {
    // Keep the latest complete route per weather in this tab, outside the ballot.
    if (active.path.length === 6) {
      active.done = true;
      active.completed[active.seed] = active.path;
    }
    save(current);
    $("studies").textContent = current.study.name;
    $("studies").title = "Switch comparisons";
    const count = current.games.filter(g => g.done).length;
    $("vote").textContent = current.vote ? "View results" : ready() ? "Vote & reveal" : "Vote · " + count + "/2";
    $("vote").title = current.vote ? "See both maker records" : ready() ?
      "Choose your preference" : "Finish one round of each test to vote";
    $("vote").classList.toggle("ready", ready() && !current.vote);
    document.querySelectorAll("[data-slot]").forEach((button, i) => {
      const {done, path} = current.games[i];
      button.textContent = label(i);
      if (!done) button.append(element("span", " " + path.length + "/6", "count"));
      button.setAttribute("aria-label", label(i) + (done ? ", completed" : ", " + path.length + " of 6 choices"));
      button.dataset.done = String(done);
      button.setAttribute("aria-pressed", String(i === current.slot));
    });
  }
  function close() {
    if (modal.open) modal.close();
    modal.replaceChildren();
  }
  function select(trial, slot = trial.slot) {
    close();
    current = trial;
    current.slot = slot;
    record("selected", trials.indexOf(current));
    const alternate = 1 - slot;
    const compare = () => !current.vote && !current.games[alternate].done;
    set(current.games[slot], {
      change: update,
      finishLabel: () => current.vote ? "View results" :
        compare() ? shortcut(alternate) : "Vote & reveal",
      finish: () => compare() ? select(current, alternate) : vote()
    });
    window.scrollTo(0, 0);
  }

  function dialog(title, style = "") {
    modal.className = style;
    const heading = element("div", "", "dialog-heading");
    const h2 = element("h2", title);
    h2.id = "dialog-name";
    modal.setAttribute("aria-labelledby", h2.id);
    const cancel = button("×", close, "dismiss");
    cancel.setAttribute("aria-label", "Close");
    cancel.autofocus = true;
    heading.append(h2, cancel);
    const content = element("div", "", "dialog-content");
    modal.replaceChildren(heading, content);
    if (!modal.open) modal.showModal();
    modal.scrollTop = 0;
    cancel.focus({preventScroll:true});
    return {heading, content};
  }

  function studies() {
    const {content} = dialog("Choose a comparison", "picker");
    content.append(element("p", "Each has its own Test A and Test B. Your place is saved when you switch."));
    for (const trial of trials) {
      const card = button("", () => select(trial), "study");
      card.setAttribute("aria-current", String(current === trial));
      const status = trial.vote ? "Voted" : current === trial ? "Playing" : "Open";
      card.append(element("small", status), element("strong", trial.study.name),
        element("span", trial.study.key === "creation" ?
          "Two makers designed a deck from the same brief and art." :
          "Two makers revised the same working game."));
      content.append(card);
    }
    if (current.vote) {
      const alternate = current.seed === 733 ? 1991 : 733;
      const replay = button(alternate === 1991 ? "Try different weather" : "Return to the original weather", () => {
        current.seed = alternate;
        current.games.forEach(g => {g.seed = alternate; g.path = ""; g.guide = 0;});
        select(current, 0);
      }, "outline");
      content.append(element("p", "Changing the weather restarts both flights and keeps your original vote."), replay);
    }
    if (online) {
      const link = element("a", "Open FunAtlas Studio →", "studio-link");
      link.href = "/studio";
      content.append(link);
    }
  }

  function unplayed() {
    const {content} = dialog("Finish both tests to vote", "gate");
    content.append(element("p", "Play one round of each test, win or lose. Make six choices per round — five flights and one free card. Practice is separate."));
    for (const [i, active] of current.games.entries()) {
      const row = element("div", "", "round");
      row.append(element("strong", label(i)), element("span", active.done ?
        "Completed ✓" : active.path.length + " of 6 choices"));
      content.append(row);
    }
    const i = current.games[current.slot].done ? 1 - current.slot : current.slot;
    const resume = button(shortcut(i) + " →", () => select(current, i), "primary");
    resume.id = "finish-test";
    content.append(resume);
  }

  function vote() {
    if (current.vote) return review();
    if (!ready()) return unplayed();
    const {content} = dialog("Which would you play again?", "ballot");
    content.append(element("p", current.study.name + " · Choose before seeing who made each game."));
    const choices = element("fieldset");
    choices.append(element("legend", "Your choice"));
    const submit = button("Save & reveal", () => {
      const checked = choices.querySelector(":checked");
      if (!checked || current.vote || !ready()) return;
      current.vote = SkyBallot.ballot(current, checked.value, notes.value);
      save(current);
      if (online) enqueue(current.vote);
      select(current);
      review();
    }, "primary");
    submit.id = "submit-vote";
    submit.disabled = true;
    for (const [key, text] of Object.entries(SkyBallot.labels)) {
      const label = element("label");
      const radio = element("input");
      radio.type = "radio";
      radio.name = "preference";
      radio.value = key;
      radio.onchange = () => {submit.disabled = false;};
      label.append(radio, element("span", text));
      choices.append(label);
    }
    const notes = element("textarea");
    notes.id = "notes";
    notes.maxLength = 800;
    notes.rows = 3;
    notes.placeholder = "A choice that surprised you, a confusing card…";
    const annotation = element("label", "What stood out? (optional)");
    annotation.htmlFor = notes.id;
    content.append(choices, annotation, notes, element("p", online ?
      "Your selection and note go to the private study server. Saving is automatic." :
      "This is an offline copy. Your choice stays in this tab."), submit);
  }

  function review() {
    const trial = current;
    const {heading, content} = dialog("Your pick · " + SkyBallot.labels[trial.vote.choice], "review");
    const delivery = element("small", status(trial));
    delivery.id = "delivery-status";
    delivery.setAttribute("role", "status");
    const utility = element("div", "", "review-tools");
    utility.append(delivery, button("Save JSON", () => SkyBallot.download(trial), "outline"),
      button(other().study.name + " →", () => select(other()), "outline"));
    heading.insertBefore(utility, heading.lastChild);
    journal(content, trial, data.policy);
  }
  $("vote").onclick = vote;
  $("studies").onclick = studies;
  document.querySelectorAll("[data-slot]").forEach((button, i) => {
    button.onclick = () => select(current, i);
  });
  modal.addEventListener("click", event => {
    if (event.target !== modal) return;
    const r = modal.getBoundingClientRect();
    if (event.clientX < r.left || event.clientX > r.right || event.clientY < r.top || event.clientY > r.bottom) close();
  });
  document.body.classList.add("paired");
  select(current);
})();
