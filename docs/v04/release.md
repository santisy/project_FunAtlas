# FunAtlas 0.4 release guide

FunAtlas is a research prototype for agents that design games. A maker can ask what happened in another game, inspect the source, challenge a proposed change and give a browser player access to one build. The maker keeps authority over the game. A vote stays separate from the research library.

## Start with one question

A player reports being forced to watch a dice animation while the match clock keeps running. Would freezing the clock solve the problem if the server must advance the match every 30 seconds?

1. Read the [original account and its limitations](collection.md#start-with-one-record). Check whether the player recommended the game overall.
2. Run the [example client](agent.md) to find and inspect the account locally. Optional live mode asks for a recommendation and then imposes a fixed deadline. Check whether the resulting comparison still changes the deadline.
3. Read the [arithmetic failure](report.md#a-convincing-answer-can-still-break-a-rule). A plausible answer can be self-contradictory.
4. Use the [playtest checker](playtest.md) on the included five-choice game to see how a maker can test a different kind of claim. A verified alternative can rule out a suggestion that arrives too late.

To play first, open the standalone game. Learn the controls in three short steps, finish each six-choice round and vote. The reveal lets you inspect the two independent production histories. **New designs** opens the comparison selector. **Shared draft** holds the card art and positions fixed. The [field notes](trials/results.md) contain spoilers.

## Choose the right snapshot

| Edition | Searchable records | Player records | Games with player records | Games with 10 Steam reviews across 3 topics |
| --- | ---: | ---: | ---: | ---: |
| Study | 15,487 | 13,316 | 4,099 | 245 |
| First update | 15,786 | 13,615 | 4,099 | 282 |
| Both updates | 16,224 | 14,053 | 4,099 | 336 |

The initial study, the makers' interactions and the benchmark questions use the study edition unless a comparison explicitly selects the updates. The offline explorer offers the additional material. To give an agent the same material, install the [two reviewed updates](updates.md#use-the-two-historical-updates) separately. Keep the selected schema and archive path together. Exiting that shell restores the previous settings. Both updates reuse earlier captures. They advance no collection dates.

| Identifier | SHA-256 |
| --- | --- |
| Study dataset | `fbf84fa6324ad1b474b24f0b383bde53cedd58cc072e031c8aeabe0be99e4a07` |
| First update | `0b697a053e2cc77cd855226201078243597e0453f807a94a9f235a9b1e81aade` |
| Second update | `7d25f74ce942f4e6da9870030c17085c130d5f59d16e780a857ba5f20f2babfd` |

The dataset identifier covers the selected data. An index edition also binds the projection and encoder. The 16,224 records count sources available to a maker. The separate SQL projection includes 19 prepared exercises. These exercises never appear as player evidence.

## What ships

| File | Purpose |
| --- | --- |
| `FunAtlas-v0.4.html` | Offline paired game with maker journals, local replay and a tab-local vote. |
| `FunAtlas-v0.4-explorer.html` | Offline evidence browser with source locators and review decisions. |
| `FunAtlas-v0.4-report.html` and `FunAtlas-v0.4-report.md` | Technical report with links to the source tree. External links require access to the repository. |
| `FunAtlas-v0.4-maker-study.html` | Twenty independent questions, both answers, citations, blind readings and a separate follow-up on two changed searches. |
| `FunAtlas-v0.4-coverage.csv` | 7,300 titles with sampling counts, retained observations, topic depth and coverage before and after the first two additions. |
| `FunAtlas-v0.4-data.zip` | Standalone tables and audit records, with a Python standard-library checker and the two updates. |
| `FunAtlas-v0.4-source.zip` | Source, lockfile, tests, research protocols, selected run records and replay tools. |
| `FunAtlas-v0.4-SHA256SUMS.txt` | Checksums of these files. Compare against an independently trusted copy. |

The [build script](../../scripts/studio/v4_release.py) produces this set with `make studio-release`. The source package uses a [file allowlist](../../scripts/studio/package.py). A browser print of the report and a [short game recording](trials.md) are optional previews. They are outside the deterministic archive build.

Some archived maker notes describe their original working directories. The older [Wispwood summary](../../eval/v02/wispwood/slot-2/summary.md) refers to its [page](../../eval/v02/wispwood/slot-2/game/index.html) and [paths](../../eval/v02/wispwood/slot-2/game/paths.json) in what is now the `game/` subdirectory. The original maker text is preserved.

## Verify a copy

On Linux, place the matching artifacts in a fresh directory. Verify before extracting. Run the source commands from the directory containing `pyproject.toml`. The Python-only table check requires Python 3.11 or later. The full development workflow uses Python 3.13.

```sh
sha256sum -c FunAtlas-v0.4-SHA256SUMS.txt
unzip -q FunAtlas-v0.4-data.zip
unzip -q FunAtlas-v0.4-source.zip
(
  cd FunAtlas-v0.4-data
  sha256sum -c CHECKSUMS.sha256 --quiet
  python3 -I -S audit/table_check.py
)
(
  cd FunAtlas-v0.4-source
  sha256sum -c CHECKSUMS.sha256 --quiet
  uv sync --frozen
  make offline studio-explorer studio-report
  cmp dist/FunAtlas.html ../FunAtlas-v0.4.html
  cmp dist/FunAtlas-v0.4-explorer.html ../FunAtlas-v0.4-explorer.html
  cmp dist/FunAtlas-v0.4-report.html ../FunAtlas-v0.4-report.html
  uv run --offline --frozen python -m research.maker_questions.reader maker-study.html
  uv run --offline --frozen python -m research.maker_questions.coverage coverage.csv
  cmp maker-study.html ../FunAtlas-v0.4-maker-study.html
  cmp coverage.csv ../FunAtlas-v0.4-coverage.csv
)
```

- **Offline reproduction.** After dependency installation, `make test` checks the local data, archived calls, decisions, replay records and tests that need neither a database nor the encoder. The [data guide](data.md) states which checks require private captures.
- **Integration.** Follow the [installation guide](../../STUDIO.md#connect-a-local-agent) and run `make verify` with PostgreSQL, pgvector, the cached encoder and a database account allowed to create disposable schemas. The [browser protocol](trials.md#reproduce-the-checks) covers separate Chromium and WebKit runs.
- **Fresh generation.** Hosted answers and agent-created games can vary across runs. The [usage meter](costs.md) reports estimates. A valid replay of a saved answer establishes which request produced it, subject to the integrity of the archive. Human assessment and external replication remain open.

## Data handling and publication

The desktop service listens on IPv4 loopback. On a remote machine use SSH local forwarding and keep the forwarded endpoint on the client loopback address. A trusted user on the same host may reach a loopback service. The workbench is intended for a single trusted account. Avoid a public proxy. Do not use this local demonstration to collect data from participants.

The hosted inbox stores preferences and optional notes locally. The offline game never transmits them. [Project feedback](feedback.md) requires an operator's review. Starting the design MCP server gives it no browser grant. Only enable hosted questions for briefs, source material and observations you can share with the provider.

The archives omit private captures, player account identifiers, provider credentials, personal ballots, model weights and private project history. A Steam recommendation refers to the reviewed game. It is separate from any preference a player records in the paired demo. Source pages may change or disappear. Public links, particularly permanent discussion links, may identify authors. Treat the collection as attributed material.

The [Wikipedia notice](wiki-notice.md) describes attribution and share-alike requirements. No project-wide license has been selected. Before public distribution the maintainer needs to choose terms for original code and data and review third-party material separately. A hosting decision and a license decision are distinct.

## What the evidence supports

The [retrieval study](depth-search.md) shows access to particular new examples. The [writer studies](report.md#do-examples-help-a-designer-follow-the-rules) document failures under constraints. The [paired trials](trials.md) show what four makers changed, which calls informed them and what paths their final rules permit. No study estimates whether independent human players prefer games made with FunAtlas.
