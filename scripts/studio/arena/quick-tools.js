/* Shared study controls. Only the active, sandboxed build receives a command. */
function roundTools({payload, build, current, byId}) {
  const frame = id => byId("panel-" + id).querySelector("iframe");
  const labels = ["A", "B"];
  const key = id => "funatlas.guide.2." + payload.id + "." + build(id).sha256;
  const buttons = [byId("help"), byId("restart")];
  const ready = new Set();
  const seen = id => {
    try { return sessionStorage.getItem(key(id)) === "done"; }
    catch { return false; }
  };
  function sync() {
    for (const button of buttons) button.disabled = !ready.has(current());
  }
  function send(command) {
    if (ready.has(current())) frame(current()).contentWindow.postMessage({kind:"round." + command}, "*");
  }
  for (const id of labels) {
    frame(id).addEventListener("load", () => { ready.add(id); sync(); }, {once:true});
    new MutationObserver(sync).observe(byId("panel-" + id),{attributes:true,attributeFilter:["inert"]});
  }
  window.addEventListener("message", e => {
    if (e.data?.kind !== "round.dismissed") return;
    const id = labels.find(letter => frame(letter).contentWindow === e.source);
    if (id) try { sessionStorage.setItem(key(id), "done"); } catch {}
  });
  buttons[0].addEventListener("click", () => send("help"));
  buttons[1].addEventListener("click", () => send("restart"));
  window.addEventListener("keydown", e => {
    if (document.querySelector("dialog[open]") || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === "?" || e.key === "Escape") send(e.key === "?" ? "help" : "dismiss");
  });
  const syncVote = () => byId("open").toggleAttribute("data-voted", byId("open").textContent.includes("View report"));
  new MutationObserver(syncVote).observe(byId("open"), {childList:true,subtree:true});
  syncVote();
  return (id, html) => {
    const intro = seen(id) ? "off" : "on";
    const guide = "<style>" + payload.guideCSS + "</style><script data-intro='" + intro +
      "'>" + payload.guideScript + "<\/script>";
    return html.replace("</body>", () => guide + "</body>");
  };
}
