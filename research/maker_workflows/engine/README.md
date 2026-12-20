# Reproducing the FunAtlas engine decision

This guide covers the [v0.5 research build](../../../docs/v05/engine-selection.md). See the [v0.5 client guide](../../../docs/v05/snapshot.md#connect-a-maker-over-mcp) for MCP arguments and [results.json](results.json) for the comparisons. The steps below require the archived study files as well as the source code.

## Start with one failure

Open `FunAtlas-Engine-Review.html` from the evidence archive in a local browser. It has no external dependencies. Use **Open cases** to compare the exact displayed responses. A record's English statement is a reviewed paraphrase. It may have lost detail from a longer review. Ratings and editorial examples have their own labels.

| Question | Study and ID | What to inspect |
| --- | --- | --- |
| Why did a record move? | Round 3, T05 | Choose **Combined vectors** and read the ranks below the diner account. Open **Hosted weighting** to see a different decision rule. Both writers saw the account. |
| Did a source support the timing? | Round 3, X02 | Compare the word in the question to the timing in each cited statement. Check the independent votes. |
| Did a diversity penalty hide an account? | Clients, N05 | Choose **Trace two searches**. In the second search of the first direct record, expand **What took the tenth slot?** Compare the weights before and after the adjustments. |
| Did an input limit prevent a good answer? | Clients, N08 | Put **Hosted reference** on the right. Compare the third record with the two cited records. Open all seven search orders. |
| Did verification help? | Round 2, T06 | Compare the menu and in-level evidence with the verifier's caveat. Try the two development checks on the same ID to see reader variation. |
| Did a revision follow the new rule? | Round 2, revised design, E02 | Expand each earlier answer. The follow-up locks the text. Check whether the two predictions concern the same choice and still differ. |

The HTML counts a question each time it appears in a panel. Across the panels there are 530 such appearances and 1,354 answer slots. Reviewers graded identical answers to the same question once per panel, leaving 1,291 responses to grade.

**How many questions did we check against individual records?** One study used 48 questions. The [other study](../../../docs/v05/engine-selection.md#where-did-the-evidence-go) reused 42 earlier questions. Pairing these 42 questions with the games and statements returned by several searches produced **1,154 combinations to grade**. The readers agreed on 1,092 combinations and identified direct evidence for 12 of the 42 questions. For the other 30, they found no direct match in the candidates they checked. Those searches covered only part of the library.

## Verify the exported evidence without installing the project

Unzip the evidence archive and work from its `FunAtlas-engine` directory. Keep the hidden `.cache/work` directory. This folder contains the disclosed experimental records. A plain Git source checkout lacks the study outputs. Run the first command before changing any files.

```sh
python3 -I -B research/maker_workflows/engine/standalone.py
```

Python 3.13 was used. The command uses the standard library and reads the local files. It validates the file list and checksums, recreates the masked layouts, recomputes paired votes and the decision rules, and checks the model receipt digests, token counts and peak tariff. It expects 18 panels and 1,709 receipts. A result of `held` means the proposed change did not meet the study’s adoption criteria. Corrupt or inconsistent input raises an error. To audit just the answer ballots use `python3 -I -B research/maker_workflows/engine/grades.py`. For a separate file integrity check on GNU systems use `sha256sum --check --quiet SHA256SUMS`.

The archive checksum is distributed separately. A manifest can reveal accidental changes. Its presence alone cannot authenticate who created an archive. Read code from a trusted copy before executing it.

For a smaller download, `FunAtlas-Engine-Audit.zip` has the same standalone verifier, decisions, response panels and usage receipts. Run `python3 -I -B standalone.py` inside the extracted `FunAtlas-audit` folder. The larger archive is required for all remaining sections.

## Reconstruct all measurements

Use an independent directory and a clean Python environment. The platform for the recorded run was Linux, Python 3.13.5 and the project's frozen dependencies. `uv sync --frozen` may fetch dependencies. Use `--offline` as well if the cache is populated. No service credentials are needed for any of the following procedures.

```sh
unset DEEPSEEK_API_KEY FUNATLAS_UPDATE FUNATLAS_ENGINE FUNATLAS_PROJECT
unset FUNATLAS_MECHANISM_PAGES FUNATLAS_AUTHORIZED_REPORT FUNATLAS_CACHE
uv sync --frozen
. .venv/bin/activate
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
study=research.maker_workflows.engine
python -m "$study.results"
python -m "$study.orders"
python -m "$study.free_orders"
python -m "$study.review" dist/FunAtlas-Engine-Review.html
python -m pytest -q research/maker_workflows/engine/test_verification.py
```

The [full audit](results.py) checks the published snapshot, seals and earlier study safeguards, and reconstructs answer presentations from original responses. It joins masked per-reader votes, exact question and case mappings, and charges including shared calls. It rechecks the hosted citation boundary, search availability, missing answers, decisions, latency percentiles and measured rank positions. It compares the result byte for byte with this folder's `results.json`. The command uses the saved independent vector scan. The next section reruns its numerical work. A grade is never inferred from the writer's own status field.

The default audit requires neither PostgreSQL nor model weights. Keep `--write` off for verification. The original operator also used `python -m "$study.accounting" --ledger` to check the private meter. That flag is only useful in the original environment. The export omits the private meter, secrets, provider reasoning, raw review captures, unadmitted draft sets, local database, model weights and earlier sealed test contents. The tariff calculation covers this engine study only. It includes retries and length limits and excludes historical collection, client subscriptions and machine time.

The 20 verification tests include altered retries, diversity penalties, hypothetical ranks beyond the real input, corrupted ballots, altered answers, duplicate rank contributions, a tied score, manifest path validation, a changed model reply with identical usage totals and a failed safety condition despite a larger direct count. They run separately from the application tests.

### Optional browser check

The static report works directly from a file URL. The check needs Node.js and Playwright with Chromium already installed. The recorded environment used Node.js 22 and Playwright 1.66.0. Make Playwright resolvable from Node, for example with `NODE_PATH` set to the absolute directory containing the installed modules.

```sh
node research/maker_workflows/engine/review_check.cjs \
  dist/FunAtlas-Engine-Review.html dist/FunAtlas-Engine-Review.pdf
```

It checks all 18 panels, every alternative answer, 504 target windows, 28 record traces across the first and second searches, 390 record orders and 27 pages. It verifies case links, both reader explanations, case navigation, narrow layouts, the worked score, six printed pages and absence of external browser requests.

## Rebuild the vector edition and replay the historical models

For this section use Linux with PostgreSQL 17, its matching pgvector extension, `pg_config` on PATH, SQLite FTS5, and Git for restoring source patches. Run as a regular local user. The test helpers create disposable databases using private Unix sockets with TCP disabled. The original installed database is unnecessary for this replay.

Run `python -m "$study.local_replay"` to recheck the paired text lists, controls and current gateway, then open every optional page and inspect its source statements. This check works before the encoder is installed.

Supply the checksum-pinned [encoder files](../../../src/funatlas/encoder_assets.py) in `.cache/models`. Only the following one-time asset installation needs network access if these files are missing.

```sh
python -c 'from funatlas.config import Settings; from funatlas.encoder_assets import MODEL_FILES, acquire; acquire(MODEL_FILES, Settings().cache)'
```

From a working copy of the archive run these offline checks. Generating the single-passage embeddings is the expensive CPU step. It can resume from a partial vector cache.

```sh
python -c 'from research.maker_workflows.engine.vectors import prepare; prepare()'
python -m "$study.encoder_check"
python -m "$study.vector_check"
python -m "$study.orders" --rebuild
python -m "$study.free_orders" --rebuild
python -m "$study.first_replay" --third --replay
python -m "$study.first_replay" --second --replay
python -m "$study.first_replay" --replay
python -m "$study.correction" run
python -m "$study.planning_audit"
python -m "$study.results"
```

The cache contains 20,133 distinct body hashes. It includes internal study texts. The public search surface has 20,114 evidence records. [The content check](encoder_check.py) orders by hash and digests the ASCII hash and each little-endian 384-dimensional float32 vector. It is independent of decimal formatting. [The numerical comparison](vector_check.py) scans every eligible player note using NumPy. [The order audit](orders.py) derives the four merged rankings independently from each original query and rewrite, preserving absences and ties. The [free-question reconstruction](free_orders.py) derives 660 original input positions, including discarded attempts, and shows the competing priorities for the last slot. Each printed triple gives weighted position, position under continued diversity selection and position actually shown. Hardware, inference libraries and tokenizers can affect numeric results. Investigate drift before drawing a relevance conclusion.

[The history helper](first_replay.py) applies recorded patches only in a private source copy, restores the earlier policy, verifies the historical hashes and uses completed receipts to reconstruct matching requests. The first study also reruns the earlier 20 public questions. Provider answers are replayed against exact input digests. Missing receipts or a different request stop the run. These calls do not create new stochastic samples. [The planner check](planning_audit.py) uses the current MCP entry point to replay first-turn plans with no answer writer. Do not enable provider flags for this study. The comparison is closed.

The fixed-history study originally stored five source paths as absolute paths. For portability we made those labels relative to the repository root. Its seven original content hashes, including those for the intervention driver, proposal code, earlier results and protocol, were checked before the edit and remain identical. The original path-bearing manifest had SHA-256 `8c458186932f4e4132fff0747ce247247eb3600d8459141590cc091ef3894bd6`. The separate fixed-history replay checks the saved prior answers and 12 actual follow-up inputs.

### Software tests

```sh
python -m "$study.check_suite"
python -m mypy --strict src/funatlas
ruff check src/funatlas/studio scripts/studio tests/studio research/maker_questions research/maker_workflows/engine
```

The first command runs all non-live `tests/studio` tests with full local integrations and a private PostgreSQL instance. It requires the two local encoder assets. Logs go under `.cache/work/engine`. The exported `verification` folder contains the clean-base and isolated-environment logs and line coverage. The second run used a fresh environment installed from `uv.lock`. Each passed 2,413 tests and covered 6,814 of 7,549 studio statements in the main process. Repeat runs are the same suite.

The test tree follows Git base `fe9880d48e417db80a851d761eda987d320151e7` with the engine, supporting study files, guide and tests. See [the exact overlay](check_suite.py). A separate earlier diagnostic on the original working directory encountered 84 setup errors in ignored legacy integration files. Missing fixtures were `conn` (45), `pool` (38) and `encoder` (1). The one studio failure there concerned a data report already being drafted for a future batch. The published file regenerates from the coverage wave (15/80), the local draft from coverage and depth (27/171). No change was made to its test or the published data to reconcile the difference.

### Optional installed MCP transport check

The original stdio comparisons use a separate local PostgreSQL database named `funatlas`, schema prefix `funatlas`, with peer authentication. Use a dedicated test installation. The installer writes to the test database. These commands are unnecessary for the offline report and historical replays above.

```sh
export FUNATLAS_EDITION=v05 FUNATLAS_DB=postgresql:///funatlas FUNATLAS_SCHEMA=funatlas
funatlas --v05 install
python -m "$study.agent_cases" run
python -m "$study.semantic" run
python -m "$study.exposure" collect
```

Each server receives a temporary home, isolated Python invocation, the requested cache path and an empty model key. The client validates the edition and reads back selected statements through `inspect_evidence`. The separate pressure test `python -m "$study.load_test" --repeat 2` records new timings and overwrites the working copy's `load-test.json`. Use a disposable copy when measuring performance. Only the original latency rows can be compared byte for byte with the published aggregate.

## Study map

| Evidence | Registration or method | Where the records live under `.cache/work/engine` |
| --- | --- | --- |
| Earlier scope and budget | [Initial protocol](protocol.md), [selection amendment](selection.md) | `calls`, each trial's JSON and peak charge |
| Unnamed player queries in the local text edition | [Two authors and two readers](local-protocol.md) | `blind`, `local` |
| Optional LLM Wiki adaptation | [Topic study](wiki-plan.md), [page validation](pages.md) | `pages`, `screen.json`, `screen-pages.json` |
| Development reader and writer | [Components](component-plan.md), [reader](reader-plan.md), [writer](writer-plan.md), [amendment](writer-amendment.md) | `dev-source`, `dev-design`, development JSON |
| Earlier public and new free questions | [First round](blind-plan.md) | `original`, `hosted`, `confirm`, corresponding panels |
| New sources, edits, follow-ups | [Second round](second-plan.md), [method update](method-replication.md) | `replication`, `replicate`, `support-dev`, `answer-dev` |
| Short passage writer | [Development decision](claim-amendment.md), [chosen reader](reader-choice.md), [third round](bridge-plan.md) | `bridge-authors`, `bridge` |
| Fixed prior suggestion | [Correction](correction-plan.md) | `correction`, `correction-followup` |
| Maker clients and source availability | [Search comparison](agent-plan.md), [availability](exposure-plan.md) | `agent`, `agent-source`, `exposure` |
| Client-side design review | [Design decisions](decision-plan.md) | `decision-authors`, `decision`, `decision-*` panels |
| Fresh semantic comparison | [Final comparison](semantic-plan.md) | `semantic`, `semantic-source` |
| Later diagnostic checks | [Planner](planning_audit.py), [citations](boundary_audit.py), [component scores](orders.py), [free searches and retries](free-orders.md), [independent scan](vector_check.py) | `planning`, `boundary.json`, `orders.json`, `free-orders.json`, `vector-check.json` |

Each answer panel has a seal, two masked versions, per-reader tab-separated votes and a decoded summary. Identical answers share one judgment within a question. The original semantic client submissions are `answers.tsv`. The grading loader expected `cases.tsv`, so the export retains both files. The verifier fails on any byte difference. A shared planner receipt contributes once to costs and once per logical route to timing.

These studies test retrieval, source handling and the content of proposed changes. Authors, clients and graders were distinct AI contexts in the same family. The measured prompts were relayed to clean contexts. Voluntary tool use, human preference and game enjoyment remain unmeasured. An agent's challenge can inform a project and a new test. It cannot silently revise the corpus.
