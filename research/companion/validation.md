# Verification record

**19 December 2026.** The base collection is frozen. We used an independent checkout of tracked files in a temporary directory outside the development tree. The browser and replay runs used neither provider credentials nor the developer’s project history. They used preinstalled dependencies, the checked browser distribution and, for the vector comparison, the pinned encoder and local passage matrix.

## Rebuild the data and the conversation

Use Linux, Python 3.13, uv and a fresh checkout. Run commands from its root. The first sync may download dependencies. The remaining commands in this section work offline. Use a new path for each export. The checker rejects changed bytes, additional files and linked directories.

```sh
uv sync --frozen
uv run --offline --frozen python -m scripts.companion.screen
uv run --offline --frozen python -m scripts.companion.export
uv run --offline --frozen python -m scripts.companion.export --check
uv run --offline --frozen python -m scripts.companion.ask
uv run --offline --frozen python -m research.companion.example
uv run --offline --frozen python -m research.companion.hosted
```

The screen independently rebuilds which notes can be shown locally and which can go to the optional writer. The exporter verifies 14 files. It preserves the historical snapshot in its own evidence table. Only keys in the reference table are available in current consultations. The terminal example opens a real MCP client. The two archived examples cover three explicit provider requests, including a real stdio consultation. The farm example checks both original replies and request digests. The puzzle example checks the stored response, selected records, outgoing request digest, citation, inspection and recheck.

The [project tests](../../tests/companion/test_project.py) cover concurrent writes, separate slugs, review decisions, stale citations, changing a brief or a build, explicit reflection on an earlier test, exact approval of a new source and rollback. They use temporary projects and a fixture update. No fresh collection is needed. The [MCP tests](../../tests/companion/test_stdio.py) also check the absence of operator capabilities from the client. A project can retain an unresolved observation indefinitely without promoting it.

## Recompute the comparisons

```sh
uv run --offline --frozen python -m research.companion.replay --full
uv run --offline --frozen python -m research.companion.withdrawal | cmp - research/companion/withdrawal.json
uv run --offline --frozen python -m research.companion.examples
uv run --offline --frozen python -m research.companion.recheck
uv run --offline --frozen python -m research.companion.comparison
uv run --offline --frozen python -m research.companion.sensitivity
uv run --offline --frozen python -m research.companion.costs
uv run --offline --frozen python -m research.companion.explorer
```

- The [primary archive](study.json.gz) has 1,515 writer and judge slots. The 24 [brief author calls](authors.json) are separate. Full replay reconstructs the selections including each index with a document removed. The [player archive](players.json.gz) has 480 writer and 562 grader calls. Exact repeated answers within a task reuse grades. The [removal diagnostic](withdrawal.py) checks which requests still contained other notes. A request count is never a question count.
- The [untitled search archive](examples.json.gz) and [diagnostic archive](recheck.json.gz) contain 1,433 and 947 receipts. The second command for a recheck can also use `--vectors PATH` to regenerate the ranking. We tested that form as well. To build the optional matrix, see the [operator guide](../../scripts/companion/README.md#optional-model-and-search-settings).
- The [written comparison](comparison.json.gz) has 830 receipts. Replay checks its author, writer and judge seals. [Sensitivity analysis](sensitivity.py) reruns parsing with no substitute ratings. [Usage](costs.py) counts prompt, cached and completion tokens and separates unresolved reservations.
- The HTML reader includes the two primary tasks and the player and written comparison follow-ups. Its [browser check](../../tests/companion/explorer.cjs) opens all 480 assignments at desktop and phone widths, exposes the details, checks for overflow, tests the controls and rejects external requests.

These checks bind the published bytes, calculations and experiment assignments. The original provider might return different answers tomorrow. The signatures cannot prove the original author's identity, authenticate every paraphrase, establish blind judgments by independent humans or recover missing provider receipts. The normalized private captures are required to verify all source byte ranges.

## Reproduce the browser work

Install the [browser prerequisites](../../scripts/companion/README.md#playtest-a-build) first. On this host a distribution Node build required external modules unavailable in the network-isolated runner. A standalone Node 22 binary worked. The study uses the lockfile under `eval/v02`. A different browser build can change checksums and geometry. Keep the project and report outside the game folder.

```sh
make studio-browsers
uv run --offline --frozen python -m research.companion.maker.evidence --browser
uv run --offline --frozen python -m research.companion.maker.interface
uv run --offline --frozen python -m research.companion.browser_check
uv run --offline --frozen python -m research.companion.recovery
uv run --offline --frozen python -m research.companion.recovery --browser
FUNATLAS_BROWSER_TESTS=1 uv run --offline --frozen pytest -q tests/companion
```

The maker check verifies two common prompts, shared files, public notes, command status, tool records and both drafts and revisions. It starts 216 fresh browser contexts. The independent interface check covers 648 keyboard routes and additional touch, help and reset checks. The earlier noodle subtree uses another 128 starts. Budgeted diagnosis compares recorded choices for 2,566 losses, plus a separate 32 browser starts on two new games. The [playtest report](playtest.md) describes which conclusions are provable under those limits.

The distributed game page adds common practice and voting controls after the maker study. Its [separate test](../../tests/companion/demo.cjs) forces both random assignments inside test browsers, exercises all 108 combinations of assignment, game and route, checks the displayed score after each action, reads the post-vote reports and drops an acknowledgement after the server has saved a vote. Reloading must retry the same payload and produce just one database entry. The test uses a temporary port and a private temporary database. The file version cannot submit to a server.

## What passed, and what failed along the way?

At source revision `a20285f`, **88 companion tests, 460 research tests and 28 Studio experiment driver tests passed**. We enabled the browser tests and removed provider credentials. The two additional checks of the document removal diagnostic at `dd32bf0` also passed. These 578 checks are separate from the PostgreSQL integration suite. The [test manifest](checks.json) gives per-module counts and a digest over every class, case name and status. The clean checkout used Python 3.13.5, Node 22.24.0 and Playwright 1.66.0 on x86-64 Linux.

```sh
FUNATLAS_BROWSER_TESTS=1 uv run --frozen pytest -q tests/companion research scripts/studio/first_turn/test_study.py scripts/studio/deliberate/test_study.py scripts/studio/validation_writer/test_study.py --junitxml=dist/companion.xml
uv run --frozen python -m research.companion.checks dist/companion.xml
uv run --frozen ruff check scripts/companion research/companion tests/companion
MYPYPATH="$PWD/src" uv run --frozen mypy --explicit-package-bases --follow-imports=silent src/funatlas scripts/companion
```

Ruff passed. Strict type checking of the 140 tracked package modules and 24 companion modules passed. The last command checks the stated targets, using imported modules for type information. A broader diagnostic also reported thousands of type errors in auxiliary scripts, including untyped experiment functions. There is no repository-wide strict typing claim. The development tree had 43 extra local source files, which explains its larger static check count.

We recorded these failures to distinguish development issues from successful release checks.

- An early local run included untracked historical unit and integration suites. It hit missing database fixtures and was terminated. A subsequent checkout under a directory named `.cache` failed isolation checks in nine cases. We left those checks in place and reran from an independent checkout outside that directory. Historical local suites are outside the tracked test set.
- The original MCP dictionary response lacked structured content. The public server now declares structured object outputs. Tests include the actual stdio transport, a denial of undeclared fields and a challenge followed by a fresh search.
- A stored example initially needed a private cache. Two public receipts now let a fresh checkout replay it. A separate receipt format fix preserved the original grades and [made the missing results explicit](sensitivity.json).
- A browser runner with missing modules produced a failed run. We tested the standalone runtime described above. The observed controls are bounded by the adapter and selected routes. The playback cannot check an intention hidden from both the interface and adapter.
- Rebuilding the screen after a missing-source guard changed one implementation digest. We compared the complete old and new decisions. The reference edition, membership, checked links and hosted subset stayed identical. The 14-file dataset verified byte for byte.
- Running the wider research suite uncovered 27 failures or setup errors. Type annotations changed two pinned historical files and broke 13 checks. We restored the original files byte for byte and annotated their callers. The other 14 controls needed inputs from the earlier engine archive. We copied 19 exact files from the original archive after verifying its SHA-256. [The fixture builder](../maker_workflows/engine/fixtures.py) verifies the unpacked bytes. The tests use the actual local archive when present, even if it is incomplete. We retained the original assertions, including the negative controls on altered judgments, ties and discarded searches.

## Checkout and download checks

At `9bba61b` all **2,690 Studio tests passed** with the full database and encoder settings. This [separate manifest](studio-checks.json) covers all 201 tracked Studio test modules. We used five groups of test files with initial letters a–d, e–k, l–p, q–t and u–z. The check rejects duplicate test identities. These counts include unit tests as well as integration cases. PostgreSQL 17, pgvector and the cached encoder were available locally.

An earlier run at `cfd2a21` had four failures in the Studio source allowlist. An alias for the older MCP configuration assumed the configuration was present even when only a single research file was being checked. The fix emits aliases only for validated entries. The original private ballot controls were retained. One group received a termination signal without an XML result and was rerun in full. The figures above are from the later complete run at one revision. The offline `make check`, the historical data overview check and the six original publication checks also passed there. Tests invoked twice by different commands do not add to the counts.

Use a clean checkout with the [Studio prerequisites](../../STUDIO.md#connect-a-local-agent). The following commands assume the local database is ready.

```sh
make check
uv run --frozen python -m research.data_recovery.overview --check
uv run --frozen python -m pytest -q --full tests/studio --junitxml=dist/studio.xml
uv run --frozen python -m research.companion.checks dist/studio.xml
```

[Offline pages](../../docs/demo/README.md) include the exact checked game and assignments. The [dataset checks](../../scripts/publication/README.md#verify-the-distribution) cover a separate distribution containing only citable notes. A successful local check does not mean a remote service has received a file.

### Installing in an empty home

A second clone used a fresh home directory, no project environment, no credentials and a populated, offline uv dependency cache. The first run of `make try` built the package, started an MCP client and displayed the two farm accounts. `make dataset` rebuilt the snapshot and loaded all four configurations through Hugging Face Datasets. These tests cover a clean application install on Linux with cached dependencies. They do not exercise the package registry, a Mac or a live upload.

Running the publication checks from a parent Make process revealed a directory banner on nested invocations. It could interfere with the stdio protocol. The launcher now suppresses that banner. [All 15 checks](publication-checks.json) passed at `eda3b40`, including a client querying the undo example through the nested Make entry point. A separate run from the extracted ZIP exposed an example that used a bare dot for the dataset path. Passing the absolute path fixed loading in Datasets 5.2.0. We verified all four Parquet files were unchanged and ran both lookups in the corrected data card.

The three manifests cover **3,283 distinct passing test identities** across the listed revisions. The combined digest over the sorted identities and statuses is `42ff5371996188a59dc42c367ddb57ecbe461a7af9f8f7b95e022b77a35fb505`. This count excludes repeated runs, elapsed-time measurements, individual browser paths and experimental grades.
