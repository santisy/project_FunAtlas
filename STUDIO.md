# FunAtlas Studio and earlier studies

This guide covers the earlier PostgreSQL editions, their MCP servers and the *Sky Post* demo. For the current reference library and *Honey Hop*, see the [FunAtlas home page](https://github.com/santisy/project_FunAtlas#readme).

Studio v0.5 counts 20,114 records including store listings. The current agent can cite [19,329 notes](https://github.com/santisy/project_FunAtlas/blob/main/research/companion/quality.md) after excluding 717 store listings and 68 other records that did not clear all checks.

<!-- v05-headline -->
[![FunAtlas v0.5. From player reviews to design evidence. 7,300 games, 981,295 distinct Steam reviews, 485,324 passages selected for screening and 16,365 searchable review notes.](docs/v05/archive.png)](#whats-in-the-data)

**FunAtlas gives AI game makers a way to research, challenge and playtest design ideas.** Ask a question over MCP, inspect the player accounts behind an answer, then give FunAtlas a browser build to try. Each playtest comes with a replay.

The [v0.5 dataset](docs/v05/overview.md) contains **20,114 searchable records**. The archive counts distinct reviews within each game. The current index draws on the first 545,678 reviews. [See which historical reviews the index includes.](docs/v05/overview.md#where-did-the-additional-reviews-come-from)
<!-- /v05-headline -->

[Play the demo](#play-the-demo) · [Explore the evidence](#whats-in-the-data) · [Connect an agent](#connect-a-local-agent) · [Engine design and evaluation](docs/v05/engine-decision.md) · [Technical report](docs/v04/report.md) · [Independent questions](research/maker_questions/README.md) · [The teapot](brand/README.md)

## What changed in v0.5

An agent can now [search for contrasting player reports, challenge a proposal and plan a test](docs/v05/engine-decision.md#what-an-agent-can-do). The optional MCP profile keeps project corrections separate from the published evidence.

**804 requests across six game groups.** On 300 design tasks, two AI reviewers preferred the evidence-assisted edit over the unaided edit 87 times, preferred the reverse 39 times and left 174 unresolved. The more complex engine did not beat simpler two-pass search. On a separate set of 300 questions about player experiences, reviewers gave the more complex engine full credit on 7. Studio kept its existing default.

[Run the optional MCP profile](docs/v05/engine-decision.md#run-the-optional-investigation-server) · [Read the two-page report](docs/v05/engine-decision.pdf) · [Replay the results offline](eval/v05/engine-decision/)

## Play the demo

In one trial an agent suggested explaining a loss before the final move. The replay showed that **all 16 paths after move three already lost**. Changing the third move left a way to win. That distinction changes what the maker should test. A late preview can teach the rule. Saving this run requires intervening earlier. [See the replay and the follow-up question](docs/v04/timing.md).

![Sky Post, a five-flight delivery game. Each card previews the next flight.](docs/v04/trials/sky-post.png)

**Sky Post** takes six choices. Fly 22 km in five flights, picking one free card after flight two. Switch between **Test A** and **Test B** at any time. The question mark reopens the tutorial. Finish one round in each test and vote to see both prompts, the makers’ decisions and the recorded exchanges with FunAtlas. Replay your six button choices in both games to see exactly where the results diverge.

To build the standalone pages use Linux, Python 3.13, [uv](https://docs.astral.sh/uv/) and GNU Make. Once dependencies are available, these commands work without a database, model download or API key.

```sh
git clone git@github.com:santisy/project_FunAtlas.git
cd project_FunAtlas
uv sync --frozen
make offline
make evidence-desk
make studio-explorer
make studio-report
```

| Open in your browser | What to try |
| --- | --- |
| [`dist/FunAtlas.html`](docs/v04/trials.md#play-and-inspect) | Play and compare two independent designs. Try the optional second comparison where both makers revise the same game. Offline votes stay in the tab. |
| [`dist/FunAtlas-v0.5-explorer.html`](docs/v05/desk.md) | Compare conflicting player accounts. Save up to eight records, add a design rule and hand the brief to an agent. |
| [`dist/FunAtlas-v0.4-explorer.html`](docs/v04/data.md) | Pick a mechanic, filter by genre and source, open a record and copy its evidence key. |
| [`dist/FunAtlas-v0.4-report.html`](docs/v04/report.md) | Review the study design, measurements, failures and limits. |

Each comparison uses two isolated Codex sessions with matching prompts, artwork, interface, time limits and tool budgets. One maker has access to FunAtlas and an independent draft playtest. In the shared-draft comparison every card illustration and position is also fixed. A preference between two games is personal evidence. Each pair combines several interventions and represents one generation per condition. Read the [trial protocol](docs/v04/trials.md) before interpreting a vote.

## What's in the data

Open the [offline evidence desk](docs/v05/desk.md) with `make evidence-desk`. Try **Split opinions** to see why players disagree about a mechanic, then save both perspectives to a design brief.

<!-- v05-data -->
**What do players do when they get stuck?** In *The Elision Effect*, one player looked up a guide. In *Spring Tales*, another solved a puzzle with a friend's help. A *Netoo* player stopped for the day. An agent testing a hint system could track each of those outcomes separately. [Read the four source accounts.](docs/v05/data/response-review.md)

[![New in v0.5. Flash read 52,952 review passages and 4,343 announcement passages. After checks and audits, 2,517 review notes and 1,373 developer updates entered search.](docs/v05/release.png)](docs/v05/overview.md#from-collection-to-searchable-records)

Gemini Decision 2 prioritizes review passages. DeepSeek Flash drafts and checks individual claims. Independent AI readers audit selected batches and individual records. Of 2,517 new review notes, 729 were individually endorsed and 1,788 came from batches that passed a sample audit.

The [installed snapshot](docs/v05/snapshot.md) includes **16,365 Steam review notes** from 4,573 games, 2,346 dated changes, 205 discussion posts, 481 Wikipedia rule summaries and 717 store leads. Compared with v0.4 and both updates, **491 games gained a first review note**.

[Browse by game](docs/v05/games.csv) · [Export the dataset](docs/v05/tables.md) · [Review pipeline](docs/v05/review-pipeline.svg) · [Audit breakdown](docs/v05/publication.svg) · [Six game groups](docs/v05/overview.md#where-did-the-additional-reviews-come-from) · [Verify the data](docs/v05/overview.md#verify-the-numbers)
<!-- /v05-data -->

The [player action audit](docs/v05/data/response-review.md) found **27 accounts across 27 games** that describe a specific situation and a player's response. The evaluated index includes 15. The [12 additional accounts](eval/v05/reviews/personal-depth/observations.jsonl) are a separate research supplement.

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

[View the original v0.4 review flow](docs/v04/review-flow.svg).

**Across all 7,300 games in v0.4 after both updates, the median was one Steam review note per game.** Among the 4,082 games with at least one note from a Steam review, the median was two. For 5,656 games we limited the first pass to six excerpts per title. Of these games, 4,328 already had at least ten reviews in the capture. The sampling cap alone put ten retained notes out of reach. Further checks screen for a specific interaction, source support and accurate labels.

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

| Group | Listed games | Games with player reports | Games with 10+ reports | Steam review notes | Discussion notes | Changes | Wiki rules |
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

In the second exercise each edition also provided 12 supported partial answers. A maker asked whether unlimited undo encouraged experimentation. The writer cited a game that let the player make as many moves as they wanted. This left the cost of reversing a mistake unclear. Going back to the saved reviews uncovered an account from *Qbik* that connected **unlimited undo** to trying other ideas. In a separate four-record experiment the writer picked that account in all three repeats. The [follow-up](research/maker_questions/README.md#following-a-missed-question-back-to-steam) preserves the original score and records which passages survived review.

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

The Studio CLI (`funatlas-studio`) and its MCP server (`funatlas-mcp`) both default to v0.4. Run `uv run --offline --frozen funatlas stats --by-genre` to check the selected dataset. `--v03` selects the earlier CLI snapshot and `--pilot` selects v0.2. For new design questions use `consult_design` or `chat --live`. Only the historical pilot uses fixed research plans.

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

Launch `uv run --offline --frozen funatlas-mcp` over stdio from the project root, or use [`.mcp.studio.json`](.mcp.studio.json). The `--offline` flag controls dependency installation. Live consultations still send the brief, conversation context and selected evidence to the provider.

To use the expanded data, [install the v0.5 index and connect a maker](docs/v05/snapshot.md#connect-a-maker-over-mcp). Set `FUNATLAS_EDITION=v05` for the server and call `dataset_status` to check the data revision, search mode and record counts. The default stays on v0.4 for reproducibility.

For v0.5 player research, start with `find_examples` using `channel=players` and inspect one account before acting on it. If the timing or cost differs, keep that difference in your brief. Use `research_player_experience` to see where each record ranked or request another page. Both searches work locally. With Flash configured, `prepare_evidence` pays for query planning and returns local candidates without generating a recommendation. [See the comparison and failure cases.](docs/v05/engine-selection.md)

| Need | Tools | Scope |
| --- | --- | --- |
| Find a precedent | `browse_games`, `find_examples`, `inspect_evidence` | [Local evidence](docs/v04/agent.md) |
| Compare accounts and dates | `compare_player_views`, `inspect_change_context` | Related observations from one title |
| Check resource limits | `compare_openings`, `trace_turn`, `analyze_refresh`, `bound_observation` | Explicit assumptions and local calculations |
| Propose a change and challenge it | `consult_design` | [Hosted dialogue](docs/v04/engine.md), with an optional follow-up in the same session |
| Remember a correction | `submit_feedback`, `feedback_status` | [Opt-in project memory](docs/v04/feedback.md) with operator review |
| Play and investigate a build | `start_playtest`, `playtest_report`, `find_recovery` | [Separate server](docs/v04/playtest.md) for one approved HTML game that waits for button presses and can replay the same moves |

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
