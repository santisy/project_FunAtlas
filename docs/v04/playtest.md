# Connect a turn-based HTML game

Run a local check before handing a build to the FunAtlas playtester. The [checker](../../scripts/studio/playtest_check.py) copies the approved runtime, clicks a deterministic sample of visible controls in offline Chromium and repeats those clicks in a fresh sandbox. It uses no database, model, API key, HTTP server or vote inbox.

## Try the archived Quick draft

Use Linux with user namespaces, Bubblewrap, Node 22 and the repository's Python environment. From the repository root, run `uv sync --frozen` and `make studio-browsers` once to install dependencies. Installation can download packages. The check itself works offline.

```sh
uv run --offline --frozen python -m scripts.studio.playtest_check \
  --allow-game eval/quick/trial/slot-2/draft/game \
  --assets eval/diner/assets --seed 733 --limit 5 --with-api
```

The [recorded check](playtest-quick.json) uses the [original grant](../../eval/quick/trial/slot-2/draft/player/access.json), including all three PNGs. It selected positions **2 → 1 → 1 → 2 → 3** in the ordered action lists. The five clicks, their five replays and the separate adapter check agreed through the final `lost` state. A loss can be a valid result. This check measures repeatability on one path. Other paths, hidden variables and human enjoyment remain untested.

## Grant your own build

```sh
uv run --offline --frozen python -m scripts.studio.playtest_check \
  --allow-game ./my-build --seed 733 --limit 12
```

Use a clean export containing `index.html` and any local files under `assets/`. The [same runtime grant](../../scripts/studio/game_player.py) used by the playtester accepts PNG, JPG, WebP, SVG, WOFF2, MP3, WAV, OGG, JS and CSS with lowercase extensions. Use `--assets DIRECTORY` for a separate asset folder mounted under `assets/`. Avoid duplicate paths. Each supplied folder is checked before filtering, with limits of 128 regular files and 36 MiB. Symlinks, hard links and special files fail the grant. Keep secrets outside the export. The sandbox receives a read-only copy and a fresh environment. The browser blocks remote requests, disables WebGL and opens `index.html?seed=733` at 1366 × 768 with reduced motion.

### Adapt the visible controls

Expose a synchronous `window.gameQA.state()` and ordinary buttons. Begin in `play`. Return a fresh, deterministic JSON object with a stable key order. Include nonnegative integer `stage` and `turn`, the phase, the ordered legal `actions` and all public facts needed to check the next move. An optional `summary` can explain the goal, counters and current choice. Keep private variables, timers and future draws out of the projection.

For each action in `play` or `reward`, render exactly one visible, enabled `button[data-action]` with a matching unique string ID. Use at most 35 actions, each ID up to 120 characters. Give the button a readable label describing its effect and cost. Keep its center clear of overlays. Use the active modal if one is open. Each legal click must visibly update the public state. End in `won` or `lost` with an empty action list. Omit `data-action` from restart, help and other interface controls.

Here is an adapter for an existing game. Substitute your own `createRules(seed)`, `renderBoard(snapshot)` and `#actions` element. The example assumes the game already returns a plain public snapshot with `phase`, `stage`, `turn`, counters and an ordered `moves` array containing `id` and `label`.

```js
let game;
const actions = document.querySelector("#actions");
function state() {
  const { moves, ...facts } = game.publicSnapshot();
  return { ...facts, actions: moves.map(move => move.id) };
}
function render() {
  const snapshot = game.publicSnapshot();
  renderBoard(snapshot);
  actions.replaceChildren(...snapshot.moves.map(({ id, label }) => {
    const button = document.createElement("button");
    button.type = "button";
    button.dataset.action = id;
    button.textContent = label;
    button.onclick = () => act(id);
    return button;
  }));
}
function act(id) {
  if (!state().actions.includes(id)) return false;
  game.play(id);
  render();
  return true;
}
function reset(seed) {
  game = createRules(seed);
  render();
}
window.gameQA = { state, reset, act };
reset(Number(new URLSearchParams(location.search).get("seed") ?? 733) >>> 0);
```

Ordinary play uses real button clicks and `state()`. Add `--with-api` to check the optional synchronous `act(id)` and `reset(seed)` capabilities used by browser-based recovery search. A third sandbox checks rejection of an invalid opening action, a legal action and a reset, then replays the sample through `act` and compares each result to the clicked version.

## Read the result

* `verified_terminal` means the sampled clicks reached an ending with matching replays. `verified_prefix` means they matched through the click limit. Increase `--limit` up to 160 to go further. Vary `--seed` within the unsigned 32-bit range to sample other paths.
* `build` hashes the entry file. `runtime` hashes the full map of granted filenames and file SHA-256 values. Each row hashes the public state and the browser's observation, including normalized screen text and ordered control labels. The driver reads up to 500 summary characters, 2,200 total screen characters and 180 characters per label. `traceSHA256` binds the resulting rows. These hashes cover the adapter's reports and sampled text. They cannot verify pixels or omitted state.
* Positions start at one. At each zero-based step the checker takes the SHA-256 of compact JSON `[seed,step]` modulo the legal count, then adds one. The sample uses no solution file or design advice.
* A failed check exits with status 1 and writes a JSON error to stderr. For a missing control, compare the current action IDs with visible, enabled buttons in the active dialog or page. For replay drift, check unseeded randomness, changing text, action order and animation timestamps. For startup errors, check browser installation, local assets and the initial phase.

## Optional metered review

Once the expanded library is installed, a trusted operator can start the separate [stdio server](../../scripts/studio/game_review.py) with the same build. Use a fresh output directory. Keep the DeepSeek key in the trusted host. Live play sends screen text, summaries and control labels to the provider. Use a build with no personal data.

```sh
FUNATLAS_EDITION=v04 uv run --offline --frozen python -m scripts.studio.game_review \
  --allow-game ./my-build --out .cache/my-first-playtest --seed 733 --limit 40
```

The `uv` offline flag controls dependency resolution. Hosted model calls still use the network. Read `playtest_report()` first and check the returned build hash. Calling `start_playtest(build)` authorizes one metered job in this server process. Poll `playtest_report(offset)` for the verified clicks and model critique. A repeated start returns the same job. After a loss, `find_recovery(build)` can search for alternatives locally. A search budget limit is inconclusive.

With explicit `FUNATLAS_PROJECT` opt-in, `submit_playtest_step` can nominate one completed replay step for local review. Pass a `selection` containing an evidence key, one-based `move` and the live report's `traceHash` as `trace`. The offline sample digest cannot authorize a submission. The nomination stays pending until an operator reviews it. See the [project feedback rules](engine.md).
