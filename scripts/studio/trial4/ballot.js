/* The assignment and progress belong to this tab. Only unacknowledged submissions
   enter the delivery queue. Every retry carries the same idempotency key. */
const SkyBallot = (() => {
  const root = "sky-post-04/";
  const labels = {A: "Test A", B: "Test B", tie: "Both equally", neither: "Neither"};
  const hex = count => [...crypto.getRandomValues(new Uint8Array(count))]
    .map(v => v.toString(16).padStart(2,"0")).join("");
  const randomBit = () => crypto.getRandomValues(new Uint8Array(1))[0] & 1;
  function read(storage, key) {
    try { return JSON.parse(window[storage].getItem(root + key)); }
    catch { return null; }
  }
  function write(storage, key, data) {
    try {
      if (data === null) window[storage].removeItem(root + key);
      else window[storage].setItem(root + key, JSON.stringify(data));
      return true;
    } catch { return false; }
  }
  const valid = (vote, pair) => vote?.pair === pair && /^[a-f0-9]{32}$/.test(vote.submission) &&
    [0,1].includes(vote.assignment) && Object.hasOwn(labels, vote.choice) &&
    typeof vote.notes === "string" && vote.notes.length <= 800;
  function ballot(trial, choice, notes) {
    return {submission: hex(16), pair: trial.study.id, assignment: trial.assignment, choice, notes};
  }
  function result(trial) {
    const [A,B] = trial.sides.map(s => s.meta), vote = trial.vote;
    return {experiment: A.experiment, pair: vote.pair, initialSeed: 733, choice: labels[vote.choice],
      notes: vote.notes, builds: {A,B}};
  }
  function download(trial) {
    const payload = new Blob([JSON.stringify(result(trial), null, 2)], {type:"application/json"});
    const url = URL.createObjectURL(payload);
    const link = document.createElement("a");
    link.download = "Sky-Post-" + trial.study.key + ".json";
    link.href = url;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 8000);
  }

  function transport(trials, update) {
    const sending = new Map();
    const key = vote => "pending/" + vote.submission;
    async function deliver(item) {
      if (item.busy || !sending.has(item.vote.submission)) return;
      item.busy = true;
      clearTimeout(item.timer);
      const stop = new AbortController();
      const timeout = setTimeout(() => stop.abort(), 6500);
      const trial = trials.find(t => t.vote?.submission === item.vote.submission);
      try {
        const response = await fetch("/feedback", {
          // Retain the loopback Origin in WebKit without sending a cross-site referrer.
          method:"POST", mode:"same-origin", credentials:"omit", referrerPolicy:"same-origin",
          cache:"no-store", redirect:"error", keepalive:true,
          headers: {"Content-Type":"application/json"}, body: JSON.stringify(item.vote),
          signal: stop.signal
        });
        const {receipt} = await response.json();
        if (!response.ok || !/^[a-f0-9]{16}$/.test(receipt)) throw Error("Unconfirmed vote");
        sending.delete(item.vote.submission);
        write("localStorage", key(item.vote), null);
        if (trial) { trial.receipt = receipt; update(trial); }
      } catch {
        item.busy = false;
        item.attempts++;
        if (trial) { trial.retrying = true; update(trial); }
        item.timer = setTimeout(() => deliver(item), Math.min(60000, 500 * 2 ** item.attempts));
      } finally { clearTimeout(timeout); }
    }
    function enqueue(vote) {
      if (sending.has(vote.submission)) return;
      const item = {vote, busy: false, attempts: 0};
      sending.set(vote.submission, item);
      write("localStorage", key(vote), vote);
      deliver(item);
    }
    for (const trial of trials) {
      if (trial.vote && !trial.receipt) enqueue(trial.vote);
    }
    try {
      for (const name of Object.keys(localStorage)) {
        if (!name.startsWith(root + "pending/")) continue;
        const vote = read("localStorage", name.slice(root.length));
        if (trials.some(t => valid(vote, t.study.id)) && name === root + key(vote)) enqueue(vote);
      }
    } catch { /* Tab state still covers reloads when local storage is disabled. */ }
    window.addEventListener("online", () => sending.forEach(deliver));
    return enqueue;
  }
  return {read, write, randomBit, valid, ballot, labels, download, transport};
})();
