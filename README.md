<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="brand/funatlas-wordmark-dark.svg">
    <img src="brand/funatlas-wordmark.svg" width="384" alt="FunAtlas">
  </picture>
</h1>

**Game design research and playtesting for agents that build games.** FunAtlas connects three parts of a maker’s workflow. Look up an interaction in a real game. Challenge a recommendation over MCP. Give a browser player access to a build and ask for a replayable report.

In one trial an agent suggested explaining a loss before the final move. The replay showed that **all 16 paths after move three already lost**. Changing the third move left a way to win. That distinction changes what the maker should test. A late preview can teach the rule. Saving this run requires intervening earlier. [See the replay and the follow-up question](docs/v04/timing.md).

<!-- v05-headline -->
[**Data at a glance**](#whats-in-the-data) · 7,300 games · 981,295 distinct Steam review texts collected · 20,114 searchable records in v0.5

[![Steam processing from 1,092,860 rows to 981,295 distinct reviews. The first wave examined 44,594 passages and published 2,502 review notes.](docs/v05/review-pipeline.svg)](docs/v05/overview.md#how-much-did-the-new-review-process-keep)

**485,324 passages eligible for screening.** [Older Steam pages](docs/v05/overview.md#where-did-the-additional-reviews-come-from) added 232,488 of them across 1,959 games. The installed edition draws from 545,678 distinct review texts. [See what made it into search.](#whats-in-the-data)
<!-- /v05-headline -->

[Play the demo](#play-the-demo) · [Explore the evidence](#whats-in-the-data) · [Connect an agent](#connect-a-local-agent) · [Technical report](docs/v04/report.md) · [Independent questions](research/maker_questions/README.md) · [The teapot](brand/README.md)

![Sky Post, a five-flight delivery game. Each card previews the next flight.](docs/v04/trials/sky-post.png)

## Play the demo

**Sky Post** takes six choices. Fly 22 km in five flights, picking one free card after flight two. Switch between **Test A** and **Test B** at any time. The question mark reopens the tutorial. Finish one round in each test and vote to see both prompts, the makers’ decisions and the recorded exchanges with FunAtlas. Replay your six button choices in both games to see exactly where the results diverge.

To build the three standalone pages use Linux, Python 3.13, [uv](https://docs.astral.sh/uv/) and GNU Make. Once dependencies are available, these commands work without a database, model download or API key.

```sh
git clone git@github.com:santisy/project_FunAtlas.git
cd project_FunAtlas
uv sync --frozen
make offline
make studio-explorer
make studio-report
```

| Open in your browser | What to try |
| --- | --- |
| [`dist/FunAtlas.html`](docs/v04/trials.md#play-and-inspect) | Play and compare two independent designs. Try the optional second comparison where both makers revise the same game. Offline votes stay in the tab. |
| [`dist/FunAtlas-v0.4-explorer.html`](docs/v04/data.md) | Pick a mechanic, filter by genre and source, open a record and copy its evidence key. |
| [`dist/FunAtlas-v0.4-report.html`](docs/v04/report.md) | Review the study design, measurements, failures and limits. |

Each comparison uses two isolated Codex sessions with matching prompts, artwork, interface, time limits and tool budgets. One maker has access to FunAtlas and an independent draft playtest. In the shared-draft comparison every card illustration and position is also fixed. A preference between two games is personal evidence. Each pair combines several interventions and represents one generation per condition. Read the [trial protocol](docs/v04/trials.md) before interpreting a vote.

## What's in the data

<!-- v05-data -->
The [optional v0.5 snapshot](docs/v05/snapshot.md) contains **16,365 Steam review notes** from 4,573 games, 2,346 dated changes, 205 discussion posts, 481 Wikipedia rule summaries and 717 store leads. Compared with v0.4 and both of its updates, **491 games gained a first review note** and 1,407 gained a previously unseen review topic.

[![Player reviews and developer announcements from selected passages through model checks and independent review to the published index](docs/v05/publication.svg)](docs/v05/overview.md#from-collection-to-searchable-records)

![Steam review coverage across six groups. Of 7,300 games, 2,727 have zero notes, 1,834 have one, 2,381 have two to nine and 358 have ten or more.](docs/v05/review-coverage.svg)

**What did the player do?** A [separate analysis](docs/v05/data/personal-actions.md) linked a game situation to the author's own decision in **15 of 8,358** selected first-person passages. Each accepted account counts as one review note. See [four different responses to getting stuck](docs/v05/data/response-review.md).

**Why keep so few notes?** Many reviews never enter the reading sample. The system checks one passage at a time for a concrete interaction and verifies who did what, under which conditions. Of 2,517 new review notes, 1,788 were outside the individually reviewed sample. Their batches passed a blind audit. A player account can motivate a test. It cannot establish how most players react.

2,165 titles had at least 100 review texts in the capture for this edition. Of these, 714 have at most one indexed review note, including 273 with none. [See the distribution](docs/v05/overview.md#how-uneven-is-coverage) or [look up a game](docs/v05/games.csv).

[Review and announcement pipeline](docs/v05/overview.md#from-collection-to-searchable-records) · [What players did](docs/v05/data/interaction-index.md) · [Evidence policy](docs/v05/data-methods.md) · [Review losses](docs/v05/data/review-loss.md) · [Screening cost and recall](docs/v05/data/production-cost.md) · [Verify the data](docs/v05/overview.md#verify-the-numbers)
<!-- /v05-data -->

<details>
<summary>Original collection and v0.4 study results</summary>

The original study contains 15,487 records. With [both review updates](docs/v04/updates.md#use-the-two-historical-updates), v0.4 has **16,224 searchable records**. Of these, **14,053 player observations** come from Steam reviews and public discussions across **4,099 games**. One note might describe a player waiting for a dice animation while their turn clock kept running.

| Source | Input | Passages sampled | New records | Earlier records | Indexed |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Steam reviews](docs/v04/collection.md#how-much-text-entered-the-pipeline) | 545,678 texts | 113,151 | 13,760 | 88 | **13,848** |
| [Steam news](docs/v04/collection.md#how-much-text-entered-the-pipeline) | 100,022 items | 28,631 | 828 | 145 | **973** |
| [Public discussions](docs/v04/community.md) | 2,740 posts | 2,391 | 205 | 0 | **205** |
| [Wikipedia](docs/v04/wiki.md) | 266 articles | 266 | 481 | 0 | **481** |
| [Store descriptions](docs/v02/data.md#from-a-tag-to-one-bounded-sample) | Earlier study | — | 0 | 717 | **717** |
| **Total** | | | **15,274** | **950** | **16,224** |

Steam returned 597,497 reviews and 104,691 news items. The input column counts distinct texts within each game after initial checks. A passage can be one or two sentences from a longer review. A Wikipedia passage can supply several rules. Store descriptions provide leads for investigation. [The archive](docs/v04/data.md) contains short attributed notes and source references. Raw captures stay private.

### Why did the original study retain few reviews per game?

![Across 7,300 games, 545,678 Steam review texts supplied 113,151 sampled passages. The index has 13,848 Steam notes including 88 earlier notes. Of all games, 3,218 have none, 1,992 have one, 1,752 have two to nine and 338 have ten or more.](docs/v04/review-flow.svg)

**The median game has one indexed Steam review note.** For 5,656 games we limited the first pass to six excerpts per title. Of these games, 4,328 already had at least ten reviews in the capture. The sampling cap alone put ten retained notes out of reach. Further checks screen for a specific interaction, source support and accurate labels.

| Game | Distinct review texts | Sampled passages | Indexed review notes |
| --- | ---: | ---: | ---: |
| Hexcells | 200 | 6 | 1 |
| Baba Is You | 528 | 72 | 13 |
| Slay the Spire | 587 | 310 | 37 including 1 earlier note |

[Look up any of the 7,300 titles](docs/v04/reviews.csv) · [Compare six groups](docs/v04/collection.md#how-much-text-entered-the-pipeline) · [Trace the six Hexcells passages](docs/v04/collection.md#why-does-a-game-with-hundreds-of-reviews-have-one-note)

<details>
<summary>Original study edition by group, before the two review updates</summary>

The catalog covers deckbuilding, puzzles, management, idle, arcade and tabletop games. A discovery group identifies how the title entered the catalog. A [listing audit](docs/v04/catalog.md) found that only 570 of 1,244 titles tagged Roguelike Deckbuilder met both criteria for a clear loop.

The frozen study edition contains **15,487 searchable records**. Its **13,316 player accounts** cover 4,099 games. The table counts retained, attributed observations. The first three numeric columns count games. A listed title can have only metadata.

| Group | Listed games | With players | With 10+ player accounts | Steam reviews | Discussion posts | Changes | Wiki rules |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Deckbuilder | 1,244 | 734 | 229 | 6,808 | 74 | 654 | 76 |
| Puzzle | 1,244 | 844 | 6 | 1,656 | 17 | 72 | 222 |
| Management | 1,244 | 643 | 4 | 1,236 | 4 | 59 | 90 |
| Idle | 1,244 | 783 | 5 | 1,412 | 106 | 83 | 19 |
| Arcade | 1,244 | 670 | 5 | 1,221 | 4 | 57 | 54 |
| Tabletop | 1,080 | 425 | 2 | 778 | 0 | 48 | 20 |
| **All groups** | 7,300 | 4,099 | 251 | 13,111 | 205 | 973 | 481 |

The original group received a second sampling pass. Each additional group includes an 80-game depth sample. Most of those groups' other titles have fewer observations. 35 pairs link opposed reactions to the same design feature. One link connects an account to an announced change. Neither kind of link proves a causal effect.

</details>

### Which games benefit from another pass?

Two optional updates added **737 individually checked Steam review notes**. The [first study](docs/v04/backfill.md) compares selection by popularity with filling gaps in coverage. The [second](docs/v04/depth-round.md) revisits previously unread passages. Of the 338 games with at least ten indexed reviews, **336** also cover three or more design topics. That includes 227 deckbuilders and 109 games in the five additional groups, up from 18 in those groups.

</details>

### Can a maker find the experience they asked about?

We compared the original v0.4 collection with its two review updates over MCP. Separate AI reviewers judged the answers without knowing the edition. A complete answer needed inspected citations supporting every requested detail.

| How the questions were written | Original | With 737 additions |
| --- | ---: | ---: |
| [From the added reviews](docs/v04/depth-answers.md), including 15 named games | 0 of 25 | 23 of 25 |
| [Without seeing the library](research/maker_questions/README.md), asking for specific experiences without game titles | 1 of 20 | 1 of 20 |

In the second exercise each edition also provided 12 supported partial answers. A maker asked whether unlimited undo encouraged experimentation. The writer cited unlimited movement. Going back to the saved reviews uncovered an account from *Qbik* that connected **unlimited undo** to trying other ideas. In a separate four-record experiment the writer picked that account in all three repeats. The [follow-up](research/maker_questions/README.md#following-a-missed-question-back-to-steam) preserves the original score and records which passages survived review.

The targeted [search check](docs/v04/depth-search.md) measures recovery of known material. The independent questions test narrow factual requests. Neither estimates general accuracy or how much players will enjoy a game. [Select the optional edition](docs/v04/updates.md#use-the-two-historical-updates) to try the two original updates.

Finding a useful source is only part of the job. In a [separate test of 24 design briefs](eval/v04/first-turn/results.md), the writer respected fixed rules less often when examples were present. We publish the [failed experiments](docs/v04/report.md#do-examples-help-a-designer-follow-the-rules) alongside successful searches.

The [collection walkthrough](docs/v04/collection.md) shows how we sample public text and turn it into short, attributed observations. Each observation has a source role and scope. Inspect the version, recorded date, local reaction and [review decisions](docs/v04/quality.md) before borrowing a design. A gameplay rule, a reported feeling and a change listed in patch notes support different claims.

```sh
uv run --offline --frozen funatlas-studio --expanded stats --by-genre
uv run --offline --frozen funatlas-studio --expanded stats --by-topic players
uv run --offline --frozen python -m scripts.studio.field.lineage g544730-r0abaf730568148-8f4bb32d19
```

Run `make studio-data` to export tables, schemas and audit records. From the extracted archive, `python -I audit/table_check.py` verifies the tables and links without installing FunAtlas. The [dataset guide](docs/v04/data.md) covers public source locators, coverage, failed candidates and limitations. Rechecking every original byte range requires the private captures. The [usage guide](docs/v04/costs.md) distinguishes metered calls, stored responses, cache hits and cost estimates.

## Connect a local agent

The CLI and design MCP server both default to v0.4. Run `uv run --offline --frozen funatlas stats --by-genre` to check the selected dataset. `--v03` selects the earlier CLI snapshot and `--pilot` selects v0.2. For new design questions use `consult_design` or `chat --live`. Only the historical pilot uses fixed research plans.

Use PostgreSQL 17 with pgvector in the `public` schema. The default is `postgresql:///funatlas` with peer authentication. Set `FUNATLAS_DB` to override it. The installer needs permission to create a schema.

<details>
<summary>Start a dedicated database with Docker Compose</summary>

Set `FUNATLAS_ADMIN_PASSWORD` and `PGPASSWORD` to different local secrets before the first run. The [Compose service](compose.yaml) maps the database to IPv4 loopback. Keep `PGPASSWORD` available to the application.

```sh
make db
export FUNATLAS_DB=postgresql://funatlas@127.0.0.1:55432/funatlas
```

</details>

```sh
make studio-lexical
make doctor
make example
```

`make doctor` checks the installed index, key presence and local usage limit without contacting DeepSeek. The [example client](scripts/studio/agent_example.py) opens an MCP session and makes three local calls to find the timer example and inspect the player's account. For multilingual vector ranking, `make setup` installs a pinned E5 search encoder. New design answers use hosted DeepSeek Flash. Only enable [metered calls](docs/v04/agent.md#optional-hosted-conversation) in a trusted process with `DEEPSEEK_API_KEY`. Keep credentials out of game code.

Launch `uv run --offline --frozen funatlas-mcp` over stdio from the project root, or use [`.mcp.json`](.mcp.json). The `--offline` flag controls dependency installation. Live consultations still send the brief, conversation context and selected evidence to the provider.

To use the expanded data, [install the v0.5 index and connect a maker](docs/v05/snapshot.md#connect-a-maker-over-mcp). Set `FUNATLAS_EDITION=v05` for the server and call `dataset_status` to check the data revision, search mode and record counts. The default stays on v0.4 for reproducibility.

| Need | Tools | Scope |
| --- | --- | --- |
| Find a precedent | `browse_games`, `find_examples`, `inspect_evidence` | [Local evidence](docs/v04/agent.md) |
| Compare accounts and dates | `compare_player_views`, `inspect_change_context` | Related observations from one title |
| Check resource limits | `compare_openings`, `trace_turn`, `analyze_refresh`, `bound_observation` | Explicit assumptions and local calculations |
| Propose a change and challenge it | `consult_design` | [Hosted dialogue](docs/v04/engine.md), with an optional follow-up in the same session |
| Remember a correction | `submit_feedback`, `feedback_status` | [Opt-in project memory](docs/v04/feedback.md) with operator review |
| Play and investigate a build | `start_playtest`, `playtest_report`, `find_recovery` | [Separate server](docs/v04/playtest.md) for one authorized turn-based HTML export |

The maker can ask for a competing explanation, challenge advice and reject a recommendation. Inspect the [source-selection study](docs/v04/source-check.md) and [correction study](docs/v04/followups.md) for examples where the assistant changed its mind or missed a constraint. A correction stays local to a project. A shared [evidence update](docs/v04/updates.md) requires a separate operator decision and can be rolled back.

## Run the private web studio

After installing an index, run `make studio-sky` and open [127.0.0.1:8866](http://127.0.0.1:8866/). The workbench uses GNU patch to load an archived game and binds to loopback. For a remote machine, forward the port through SSH. Hosted votes retry automatically and go to a [private inbox](docs/v04/trials.md#inspect-hosted-votes-locally). Keep that inbox out of the repository.

For explicit hosted questions and the checked explorer, build the explorer first, then start the server with this command.

```sh
uv run --offline --frozen python -m scripts.studio.workbench --sky --live \
  --explorer dist/FunAtlas-v0.4-explorer.html
```

## Verify the results

| Command | Checks |
| --- | --- |
| `make studio-field` | Reconcile samples, decisions, receipts and released evidence offline. |
| `make test` | Check formatting, lint, types, archived studies and unit tests. |
| `make verify` | Add disposable PostgreSQL schemas and tests with the cached encoder. |
| `make studio-qa-browsers` | Install Playwright and both browser builds for the [browser checks](docs/v04/trials.md#reproduce-the-checks). |
| `make studio-release` | Verify archived QA and export source, dataset, technical report, playable HTML and explorer under `.cache/studio/`. |

Browser checks use Node 22. Playing an untrusted export requires a Linux sandbox with user namespaces and Bubblewrap. Reachability, replay and control behavior can be verified automatically. Evaluating enjoyment requires players.

## Project status

FunAtlas v0.4 is a research prototype. The [release guide](docs/v04/release.md) identifies the study snapshots, verification limits and decisions still open. The [earlier single-round study](docs/v03/quick/report.md), [diner experiments](docs/v03/diner/report.md), [Wispwood runs](docs/v03/report.md) and [original design experiments](docs/v02/design.md) use separate snapshots. Raw review bodies, real ballots, credentials and model weights are excluded. No project license has been selected. Wikipedia derivatives have their own [attribution and share-alike notice](docs/v04/wiki-notice.md). Other third-party materials retain their respective rights.
