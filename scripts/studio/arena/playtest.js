/* This review edition keeps the original pair and every vote in its original order. */
(async () => {
  "use strict";
  const byId = id => document.getElementById(id);
  const payload = JSON.parse(byId("pair").textContent);
  byId("pair").remove();
  const report = payload.review;
  // The archived HTML and rule hashes stay intact. Both frames get the same layout fixes.
  if (report.displayCSS) {
    for (const game of payload.games) {
      for (const key of ["html", "draft"]) {
        if (game[key]) game[key] = game[key].replace("</head>", "<style>"+report.displayCSS+"</style></head>");
      }
    }
  }
  const title = report.diner ? "Midnight Noodle Club" : "Wispwood";
  const downloadName = "FunAtlas-" + title.replaceAll(" ", "-");
  const snapshot = report.snapshot;
  const online = report.online && location.protocol === "http:";
  const letters = ["A", "B"];
  const labels = {A:"Test A", B:"Test B", tie:"Both equally", neither:"Neither"};
  const dialog = document.querySelector("dialog");
  const ballot = byId("ballot");
  const confirm = ballot.querySelector("button");
  const visited = new Set(), ready = new Set();
  const storageKey = id => (report.diner ? "funatlas.diner." : "funatlas.wispwood.") + id;
  const randomId = () => Array.from(crypto.getRandomValues(new Uint8Array(16)),
    byte => byte.toString(16).padStart(2, "0")).join("");
  function read(id) {
    try {
      const key = storageKey(id);
      const data = JSON.parse(sessionStorage.getItem(key) || (online ? localStorage.getItem(key) : null));
      if (data && [0,1].includes(data.assignment)) return data;
    } catch { /* Local storage may be disabled. */ }
    return null;
  }
  const original = read(report.originalId);
  const saved = read(payload.id);
  const prior = snapshot ? snapshot.pair !== payload.id :
    !saved?.vote && payload.id !== report.originalId && !!original?.vote;
  const session = snapshot ?? (prior ? original : saved);
  const pair = prior ? report.originalId : payload.id;
  const assignment = session?.assignment ?? report.fixedAssignment ?? original?.assignment ?? crypto.getRandomValues(new Uint8Array(1))[0] % 2;
  const index = letter => letter === "A" ? assignment : 1 - assignment;
  const build = letter => payload.games[index(letter)];
  const side = letter => report.sides[index(letter)];
  const submission = session?.submission || randomId();
  let vote = Object.hasOwn(labels, session?.vote?.choice) ? session.vote : null;
  let receipt = session?.receipt || "";
  let current = "A", sending = false, retryTimer = 0, attempts = 0, rejected = false;
  function remember() {
    try {
      if (!snapshot) {
        const data = JSON.stringify({assignment, vote, submission, receipt});
        sessionStorage.setItem(storageKey(pair), data);
        if (online && vote) localStorage.setItem(storageKey(pair), data);
      }
    } catch { /* The playtest also works in memory. */ }
    if (vote) byId("open").querySelector("span").textContent = "View report";
  }
  remember();
  if (online) {
    confirm.textContent = "Vote & see report";
    byId("privacy").textContent = "Voting saves your choice, note and game IDs in this browser and on the private FunAtlas server. Nothing is sent to a model.";
  }
  if (report.studio) {
    const brand = document.querySelector(".brand");
    const back = document.createElement("a");
    back.href = "/studio";
    back.target = "_blank";
    back.rel = "noopener";
    back.className = "studio-link";
    back.setAttribute("aria-label","Open FunAtlas studio");
    back.append(brand.querySelector("svg"),brand.querySelector("span"));
    back.querySelector("span").textContent = "FunAtlas Studio";
    brand.prepend(back);
    const initial = !report.revision && location.pathname === "/" && !report.diner;
    const alternate = document.createElement(initial?"span":"a");
    if(!initial)alternate.href = report.diner ? "/wispwood" : report.revision ? "/original" : "/";
    alternate.textContent = report.diner ? "Wispwood archive" : initial || report.revision ? "Original pair" : "Latest pair";
    alternate.className = "alternate";
    brand.querySelector("small").replaceWith(alternate);
  }
  // Fetch each shared image once. The two sandboxed games still get data URLs only.
  const resources = Object.entries(payload.art).filter(([,url])=>url.startsWith("/art/"));
  if (resources.length) {
    const status = document.querySelector(".loading");
    const buttons = [byId("tab-A"),byId("tab-B"),byId("open")];
    buttons.forEach(b=>b.disabled=true);
    let count=0;
    const progress=()=>{status.textContent="Loading "+title+" · "+count+" / "+resources.length;};
    progress();
    async function load([name,url]) {
      const controller=new AbortController();
      const timeout=setTimeout(()=>controller.abort(),20000);
      try {
        const response=await fetch(url,{mode:"same-origin",redirect:"error",signal:controller.signal});
        if(!response.ok||response.headers.get("content-type")!=="image/webp")throw Error("Missing image");
        const blob=await response.blob();
        payload.art[name]=await new Promise((resolve,reject)=>{
          const reader=new FileReader();
          reader.onload=()=>resolve(reader.result);
          reader.onerror=()=>reject(reader.error);
          reader.readAsDataURL(blob);
        });
        count++;progress();
      } finally {clearTimeout(timeout);}
    }
    const results=await Promise.allSettled(resources.map(load));
    if(results.some(r=>r.status==="rejected")){
      status.textContent="The connection stalled. ";
      const retry=document.createElement("button");
      retry.className="primary";retry.textContent="Retry loading";
      retry.onclick=()=>location.reload();status.append(retry);return;
    }
    buttons.forEach(b=>b.disabled=false);
  }
  function select(letter, focus = false) {
    current = letter;
    for (const id of letters) {
      const on = id === letter;
      const button = byId("tab-" + id);
      button.setAttribute("aria-selected", String(on));
      button.tabIndex = on ? 0 : -1;
      byId("panel-" + id).inert = !on;
    }
    if (focus) byId("tab-" + letter).focus();
    if (ready.has(letter)) visited.add(letter);
    document.querySelector(".loading").hidden = ready.has(letter);
  }
  for (const letter of letters) {
    const tab = byId("tab-" + letter);
    tab.addEventListener("click", () => select(letter));
    tab.addEventListener("keydown", event => {
      if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) {
        event.preventDefault();
        const target = {Home: "A", End: "B"}[event.key] ?? (letter === "A" ? "B" : "A");
        select(target, true);
      }
    });
    const frame = byId("panel-" + letter).querySelector("iframe");
    frame.addEventListener("load", () => {
      ready.add(letter);
      if (current === letter) select(letter);
    }, {once: true});
    // Only local image paths change. Each sandbox keeps its own document alive.
    frame.srcdoc = build(letter).html.replace(/assets\/(?:cards|scene|hero)\.png/g, name => payload.art[name]);
  }


  function exportedVote() {
    const builds = {};
    for (const id of letters) {
      const {sha256, used, successes} = build(id);
      builds[id] = prior || report.diner ? report.original[index(id)] : {sha256, funatlas:used, successfulCalls:successes};
    }
    return {experiment:"FunAtlas "+title, pair, initialSeed:733, choice:labels[vote.choice],
      notes:vote.notes, builds};
  }
  function download(filename, data) {
    const link = document.createElement("a");
    link.download = filename;
    link.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], {type:"application/json"}));
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 5000);
  }
  function delivery() {
    const target = byId("delivery");
    if (!target) return;
    target.textContent = snapshot ? "Offline copy of your original vote"
      : !online ? "Saved in this tab only."
      : receipt ? "Saved · " + receipt
      : rejected ? "The server rejected this ballot. Your local copy is still available."
      : sending ? "Saving…"
      : "Waiting for the server. Retrying automatically…";
  }
  async function send() {
    if (!online || snapshot || !vote || receipt || sending || rejected) return;
    clearTimeout(retryTimer);
    sending = true;
    delivery();
    const abort = new AbortController();
    const timeout = setTimeout(() => abort.abort(), 9000);
    try {
      const response = await fetch("/feedback", {
        // Preserve the loopback Origin on WebKit while never sending a cross-origin referrer.
        method:"POST", mode:"same-origin", referrerPolicy:"same-origin", credentials:"omit", redirect:"error", cache:"no-store",
        headers:{"Content-Type":"application/json"},
        body:JSON.stringify({submission, pair, assignment, choice:vote.choice, notes:vote.notes}),
        signal:abort.signal,
      });
      if (!response.ok) {
        rejected = [400, 409, 413, 415, 422].includes(response.status);
        throw Error("Missing receipt");
      }
      const data = await response.json();
      if (!/^[a-f0-9]{16}$/.test(data.receipt)) throw Error("Invalid receipt");
      receipt = data.receipt;
      remember();
    } catch { /* A retry uses the same submission ID, including after a reload. */ }
    finally {
      clearTimeout(timeout);
      sending = false;
      delivery();
      if (!receipt && !rejected) {
        retryTimer = setTimeout(send, Math.min(60000, 1500 * 2 ** attempts++));
      }
    }
  }

  function evidenceData() {
    const {prompt,promptHash,inputHash,assets,model,original,originalId} = report;
    const tests = Object.fromEntries(letters.map(id => [id, {
      ...side(id), authored:original[index(id)], played:exportedVote().builds[id],
    }]));
    return {pair, originalId, prompt, promptHash, inputHash, assets, model,
      reviewPrompt:report.reviewPrompt, reviewHash:report.reviewHash, protocol:report.protocol,
      displayCSS:report.displayCSS,tests};
  }
  function comparison() {
    dialog.classList.add("review");
    byId("heading").textContent = "How the games were made";
    byId("explain").hidden = true;
    byId("privacy").hidden = true;
    const result = byId("result");
    const resultData = exportedVote();
    renderReview({
      root: result, report, vote, labels, side, art:payload.art, resultData,
      replay:(id,draft=false,other=false)=>watchRun(draft ? {html:build(id).draft} : build(id),
        payload.art,payload.replay,other ? side(id).alternative : draft ? side(id).draftRun : side(id).playthrough,draft,other),
      evidence:()=>download(downloadName+"-evidence.json",evidenceData()),
      saveVote:byId("download")
    });
    delivery();
  }

  function renderDialog() {
    const first = !vote && visited.size !== 2;
    byId("first").hidden = !first;
    ballot.hidden = first || !!vote;
    byId("result").hidden = !vote;
    if (first) {
      byId("heading").textContent = "Try both games first";
      byId("explain").textContent = "Switch with the tabs at the top. You can come back to the same hand in either game.";
      byId("try-other").textContent = "Play Test " + (current === "A" ? "B" : "A");
    } else if (!vote) {
      byId("heading").textContent = "Which game would you play again?";
      byId("explain").textContent = "After you choose, compare the prompts, game rules and FunAtlas requests side by side.";
    } else if (!dialog.classList.contains("review")) {
      comparison();
    }
  }
  function openDialog() {
    renderDialog();
    dialog.showModal();
    dialog.scrollTop = 0;
  }
  byId("open").addEventListener("click", openDialog);
  byId("close").addEventListener("click", () => dialog.close());
  byId("try-other").addEventListener("click", () => {
    dialog.close();
    select(current === "A" ? "B" : "A", true);
  });
  dialog.addEventListener("click", event => {
    if (event.target !== dialog) return;
    const r = dialog.getBoundingClientRect();
    if (event.clientX < r.left || event.clientX > r.right || event.clientY < r.top || event.clientY > r.bottom)
      dialog.close();
  });
  ballot.addEventListener("change", () => { confirm.disabled = !ballot.elements.choice.value; });
  ballot.addEventListener("submit", event => {
    event.preventDefault();
    if (vote || visited.size < 2 || !ballot.elements.choice.value) return;
    vote = {choice:ballot.elements.choice.value, notes:byId("notes").value.trim()};
    remember();
    renderDialog();
    byId("close").focus();
    dialog.scrollTop = 0;
    send();
  });
  byId("download").addEventListener("click", () => {
    if (vote) download(downloadName+"-result.json", exportedVote());
  });
  if (snapshot) openDialog();
  if (online) {
    window.addEventListener("online", send);
    window.addEventListener("pageshow", send);
    document.addEventListener("visibilitychange", () => { if (!document.hidden) send(); });
    send();
  }
})();
