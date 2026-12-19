# Reproduce the Wispwood comparison

## Play locally

Each HTML file contains two complete English games and the three PNGs. Open it in a current desktop browser. No installation, login or server is needed. Pick a card to travel, watch the blue energy costs and choose **End Turn** when ready. Ward absorbs the loss shown for the coming night. Reach the third gate while the fox still has Light. **?** opens the game's own guide.

Use **Test A** or **Test B** to change games at any time. The other hand stays where you left it until you reload or close the page. **Vote & reveal** offers four responses after both games have been opened. A choice and optional note stay in this tab. Choose **Save result** to export a local JSON file. Refresh resets both runs. If browser settings block session storage, refresh also forgets the vote and the label assignment. The labels are randomized separately for each pair.

- `FunAtlas-Wispwood.html` contains the first playable pair. Both game files and action paths survived an interrupted CLI process. Neither author submitted a final completion receipt.
- `FunAtlas-Wispwood-replication.html` contains a fresh independent run of the same brief. Each game has its own complete CLI receipt.

## Rebuild the pages without contacting a model

The source archive has one copy of each input image. Run commands from its root on Linux with Python 3.13 and uv. Dependency installation can use the network. Rebuilding the HTML uses only local files. The verification commands below never request a model turn.

```sh
sha256sum -c CHECKSUMS.sha256
uv sync --frozen
uv run --offline --frozen python -m scripts.studio.arena_site --out dist
uv run --offline --frozen python -m scripts.studio.arena_pilot --out dist
uv run --offline --frozen pytest -q tests/studio/test_arena.py
```

The pilot can also be served with `uv run --offline --frozen python -m scripts.studio.serve --loopback --pilot`. For the repeat omit `--pilot`. Both modes use the same root on IPv4 loopback port 8866. Run one at a time. The server does not collect votes. Other users or processes on the same machine could reach a loopback listener. Prefer the local HTML for a fully offline test.

## Replay the browser checks

Install Node 22, npm and Bubblewrap. The local Linux kernel must allow unprivileged user namespaces. The shared Playwright lockfile lives under `eval/v02`. The browser checks use an isolated namespace without a network peer. The game has a read-only mount. Each test gets its own disposable context.

```sh
make studio-browsers
uv run --offline --frozen python -m scripts.studio.arena_release materialize --out .cache/proof/repeat
uv run --offline --frozen python -m scripts.studio.arena_release materialize --out .cache/proof/pilot --pilot
uv run --offline --frozen python -m scripts.studio.arena_play dist/FunAtlas-Wispwood.html --out .cache/proof/pilot-shell
uv run --offline --frozen python -m scripts.studio.arena_play dist/FunAtlas-Wispwood-replication.html --out .cache/proof/repeat-shell
for pair in pilot repeat
do
  uv run --offline --frozen python -m scripts.studio.arena_qa --pair ".cache/proof/$pair" --out ".cache/proof/$pair-qa" --seeds 128
  uv run --offline --frozen python -m scripts.studio.arena_controls --pair ".cache/proof/$pair" --out ".cache/proof/$pair-qa"
  uv run --offline --frozen python -m scripts.studio.arena_controls --suite openings --pair ".cache/proof/$pair" --out ".cache/proof/$pair-qa"
done
```

A standalone game directory holds `index.html`, `assets`, `paths.json` and `verify.cjs`. The pilot uses the same independent Node harness on both sides. In the repeat each author supplies its own Node harness. The external Chromium script checks the full visible game for both. Its recorded playthroughs start with a new navigation and use actual DOM input. Screen size, motion and font rendering may vary on other devices. The state hashes exclude animation time.

## Audit the research calls

The JSONL files use SHA-256 over canonical JSON for messages and tool responses. The content digests for files are SHA-256 over their original bytes. The submitted input digest and the CLI-reported input digest describe different serializations. Compare each field across the two authors. The server event includes the tool name, request arguments, success status and result digest. A successful receipt can be checked again without invoking a generative model.

For a direct replay install the [local vector edition](../../STUDIO.md#connect-a-local-agent) with PostgreSQL, pgvector and the pinned E5 retrieval encoder. Use the recorded CLI version, a matching Python 3.13 system interpreter, Linux Bubblewrap and socat. Replay uses a clean CLI without a user login. It calls the MCP server directly, sends zero model turns and uses the same frozen research index.

```sh
uv run --offline --frozen python -m scripts.studio.arena_evidence --pair eval/v03/pilot --out .cache/proof/pilot-replay.json
uv run --offline --frozen python -m scripts.studio.arena_evidence --pair docs/v03/results --out .cache/proof/repeat-replay.json
```

The replay compares successful responses using the three fields in the CLI's recorded MCP result. It checks a failed call only for failure status. Machine-specific timing is excluded.

## Commission a fresh independent pair

This optional step uses an authenticated Codex subscription, network access to the model provider and two real model turns. It is separate from playing, building the HTML, testing or replaying the research calls. The live harness targets Linux x86-64 with Codex CLI 0.177.4, its bundled execution host and ripgrep, Node 22, socat, Bubblewrap and the vector edition above. The trusted CLI uses its existing local file login as a read-only bind mount. The game-writing shell has no read access to that file. No credentials ship with the archive.

```sh
uv run --offline --frozen python -m scripts.studio.arena_run --live --out .cache/new-independent-pair
```

Use a new output directory each time. Reserve the same resources for both authors. Do not use any previous game as a starting project. Inspect completion status, inventory, calls and matching input digests before testing the new builds. Preserve every attempt, including failures. A new pair can differ even at identical settings because model sampling is stochastic. Seed 733 fixes the game's random stream only.
