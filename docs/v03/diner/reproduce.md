# Repeat the v0.3 checks

These commands reproduce the earlier multi-round study. For the current single-round demo, start with [the quick checks](../quick/report.md#reproduce-without-model-calls). Run from the repository root or the root of an extracted source archive. The deterministic checks use the archived maker outputs and recorded model receipts. A fresh model run can make different decisions. No private account or network is needed to verify the records after dependencies are installed.

## Offline checks

```sh
# Source archives include this manifest. Git checkouts have their own object hashes.
if [ -f CHECKSUMS.sha256 ]; then sha256sum -c CHECKSUMS.sha256; fi
uv sync --frozen
uv run --frozen funatlas-studio --current stats
uv run --frozen python -m scripts.studio.diner_site --out dist/midnight.html
uv run --frozen python -m scripts.studio.diner_release --out dist/checked
make studio-unit
```

The release command requires a new output directory. It verifies both prompt hashes, artwork, independent thread fingerprints, matched limits, raw consultation replies, evidence keys and excerpts, both playthroughs, the first-build delivery, revision probes and browser record hashes. It exports the portable HTML, data views, source, illustrations prompt log, report and checksums. Hashes detect drift within this package. They are not signatures from a model provider.

## Database and retrieval

Use PostgreSQL 17 and pgvector. `FUNATLAS_DB` sets the DSN and `FUNATLAS_SCHEMA` sets a private schema. The default schema is `funatlas`. The first install fetches a pinned search encoder. `make studio-lexical` skips the encoder. Use the vector edition to repeat the measurements.

```sh
make studio-install
make studio-verify
uv run --frozen python -m scripts.studio.replay_search --out dist/search-replay.json
uv run --frozen python -m scripts.studio.design_retrieval --current --cache eval/v02/design/rewrites --out dist/retrieval.json
uv run --frozen python -m scripts.studio.diner_retrieval --out dist/transfer.json
uv run --frozen python -m scripts.studio.diner_recheck --slot eval/diner/trial/slot-2 --out dist/recheck.json
```

The first comparison reruns all seven archived MCP searches. The next two use 41 historical questions, 12 dialogue follow-ups and 20 development questions. The last command holds the follow-up and model expansions fixed while comparing retrieval. Its optional `--live` switch generates a new answer and incurs charges. The retained `new_answer` in `recheck.json` predates the final transfer-question format. In the current engine, `citation_mode=record` indicates that the source text comes directly from the selected note. The optional `payment` object shows remaining energy after each payment, maximum unrelated spending and the smallest prior spend that prevents paying both costs. Null means the corresponding payment or spending case is unavailable.

## Browser and game checks

Use Linux with user namespaces, Bubblewrap, Node 22 and the Playwright browser dependencies. Run these commands in a private working directory. The full replay needs the matching Playwright version, JS runtime and browser engines. Browser captures remain in the chosen QA folder.

```sh
make studio-browsers
eval/v02/node_modules/.bin/playwright install webkit
uv run --frozen python -m scripts.studio.diner_verify --out dist/game-checks
uv run --frozen python -m scripts.studio.diner_check --out dist/browser
uv run --frozen python -m scripts.studio.diner_check --engine webkit --out dist/browser
```

`diner_verify` combines the shared PNGs with the exact maker files in temporary directories. It tests visible buttons, legal and illegal transitions, previews, counters, deck inspection, reward choices, win and loss routes, independent win witnesses, revision probes and a bounded recovery analysis. `diner_check` creates a new ephemeral loopback server and disposable ballot database. It loses one real acknowledgement after the write, then compares the JSON exported in the browser to the stored result. It also checks the offline file and walks the two original replays and the alternative path one action at a time. The viewer is a local experiment. A determined reader can inspect its embedded report before voting.

## Connect a clean agent

Start the standard MCP process from the installed source directory. Use `uv run --offline --frozen funatlas-mcp` over stdio or use the bundled `.mcp.studio.json` in clients which support it. A new server process begins a fresh conversation. An existing process accepts `new_project=true` for a fresh design. Keep the client environment separate from the evidence store and comparison outputs if using this for a controlled study.

| Tool | When to use it |
| --- | --- |
| `consult_design` | Supply your question, optional game brief, one observation and up to three evidence keys. Challenge a premise in the same session. |
| `browse_games` | Resolve a title or find an exact AppID. Check the coverage class. |
| `find_examples` | Search one to sixteen evidence records. Filter-only searches may omit the query. `neighbors` indicates ranked similarity. `alternatives_only` discloses relaxed conditions separately. |
| `inspect_evidence` | Supply the edition and keys from a result. Read the full statement, version, location and limitation before citing it. |
| `compare_openings`, `trace_turn`, `analyze_refresh`, `bound_observation` | Optional deterministic calculations for a supported rule or observation. These tools have explicit assumptions and no privileged access to the game. |

The design service uses the current edition. The earlier `funatlas-mcp-pilot` and `ask` CLI operate on the earlier research workflow. Keep them separate when interpreting the records.

## Authorize one private game

A game must have an `index.html` entry point and expose synchronous `gameQA.reset(seed)`, `gameQA.state()` and `gameQA.act(action)`. Supply the public state fields and enabled, labeled `button[data-action]` elements described in `eval/diner/brief.txt`. The player policy receives visible text and indexed controls. Its own move IDs and reference solutions stay out of its prompt. The recorded states are checks over the public adapter. A missing hidden variable cannot be verified by that adapter.

```sh
uv run --frozen python -m scripts.studio.game_review \
  --allow-game eval/diner/trial/slot-2/final/game \
  --assets eval/diner/assets --out dist/new-trial \
  --search-budget 5000 --factory createKitchen
```

This is a separate stdio server. The example names the pure rules factory supplied by one game. For another game, omit `--factory` to traverse the public browser adapter. The host grants one runtime copy, never a caller-selected path or URL. Start with `playtest_report()` to obtain the approved digest. Calling `start_playtest(build)` starts one paid playthrough. Poll `playtest_report(offset)` for the ten-action pages. A repeated start returns the same job. For a loss, `find_recovery(build)` starts or polls one offline search without additional inference. It returns the alternative labels starting at the divergence. Only `found` includes a verified winning continuation. `budget_limit` is inconclusive. A different seed or an incomplete adapter changes what can be established.

## Metered work

Set `DEEPSEEK_API_KEY` only in the trusted service environment. Live consultation sends the explicit design context and selected evidence to DeepSeek. The playtest profile sends game UI observations. Neither service needs access to a ballot database. The usage ledger stores hashes and counts under the user's private data directory. The daily limit in this research configuration is CNY 1.30 UTC, independent of the provider account balance. The CLI maker's own model consumption is separate.

```sh
uv run --frozen python -m scripts.studio.diner_questions --live --out dist/new-opening.json
uv run --frozen python -m scripts.studio.diner_rules --live --out dist/new-rule-review.json
uv run --frozen python -m scripts.studio.workbench --live --diner
```

The rule review submits the first eight archived Studio proposals to the same model without source records. It stores a concern or null and checks that each concern points to a literal span of the original proposal. This diagnostic never changes a live answer. The observed false positives are discussed in the report.

In a second terminal with the browser prerequisites, `NODE_PATH="$PWD/eval/v02/node_modules" node scripts/studio/studio_dialogue.cjs --live dist/new-web.json webkit` repeats two paid UI questions in an isolated browser profile. This probe never opens the ballot route.

Fresh authoring uses `scripts.studio.diner_run` on a configured Linux research host with native Codex, a file-based login, Bubblewrap, socat, the approved inference path, matching model access and Playwright. A `--check --out NEW_PATH` run checks the two empty contexts. A distinct `--live --out ANOTHER_NEW_PATH` run uses paid generation, two maker turns and separate playtests. The maker profile explicitly approves the scoped design tool during the study. Do not import that approval into an unrelated session. `diner_freeze` copies only the public artifacts from a completed run. The game-specific revision probes must be redesigned for genuinely new games.

For the private host, use a loopback-only authenticated tunnel, for example `ssh -N -L 127.0.0.1:8866:127.0.0.1:8866 USER@HOST`. Open `http://127.0.0.1:8866/` locally. A loopback bind excludes remote clients connecting directly to that port. Other processes on a trusted host remain within its trust boundary.
