<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="brand/funatlas-wordmark-dark.svg">
    <img src="brand/funatlas-wordmark.svg" width="384" alt="FunAtlas">
  </picture>
</h1>

**A game design research and playtesting tool for AI agents.** A game maker can search versioned evidence, challenge a suggestion over MCP and ask a browser player to try a specific build. The maker keeps control of the design.

In one trial, the reviewer suggested a clearer preview on the **fifth and final move**. Replaying the earlier choices showed that the **third move** had already ruled out every win. The maker challenged the advice and changed when the game warns players about extra servings. [Inspect the decision and the possible endings](docs/v03/quick/report.md#check-the-third-decision).

[Try the demo](#play-the-demo) · [Explore the data](#whats-in-the-data) · [Connect an agent](#connect-a-local-agent) · [Read the study](docs/v03/quick/report.md) · [Logo files](brand/README.md)

![Midnight Noodle Club. Two cats have different orders, and each card shows what both cats will eat.](docs/v03/quick/midnight-noodle-club.png)

## Play the demo

**Midnight Noodle Club** takes five moves per game. Build the standalone viewer on Linux with Python 3.13, [uv](https://docs.astral.sh/uv/) and GNU Make. After dependency installation, you can play and review the saved runs offline without a database or API key.

```sh
git clone git@github.com:santisy/project_FunAtlas.git
cd project_FunAtlas
uv sync --frozen
make offline
```

Open **`dist/FunAtlas.html`** in a browser. Without Make, run `uv run --frozen python -m scripts.studio.diner_site --quick --out dist/FunAtlas.html`.

1. Read both lines on **one card**. They tell you what Miso and Nori will eat. Tap it during the guide to preview the next menu for free.
2. Select **Start playing**. Fill both orders in five taps. Switch between **Test A** and **Test B** at any time. Each game keeps its own progress.
3. Select **Vote & reveal** after visiting both games. Compare the prompts, tool calls, revisions and replays side by side. Offline votes stay in the tab unless you export them.

Two isolated Codex sessions received the same [brief](eval/quick/brief.txt), [artwork](eval/diner/assets/), preview tool, budget and [revision request](eval/quick/review.txt). One had to consult FunAtlas and review an automated trial. The shared tutorial and controls came later. A preference between these games cannot isolate the effect of a single tool.

## What's in the data

The v0.3 snapshot covers **1,244 released Steam titles** tagged Roguelike Deckbuilder. Of these, 687 have searchable evidence and 557 have catalog metadata only.

| Evidence | Records | What a maker can learn |
| --- | ---: | --- |
| Store descriptions | 717 | Find candidate mechanics across 678 games. Check them against actual play. |
| Dated developer changes | 145 | See what changed in a specific version and which conditions applied. |
| Individual player accounts | 88 | Identify a possible reaction or competing explanation to test. |

The 233 reviewed notes cover 40 focus games. Some also have store leads. Each record carries its source role and limitations. A single review cannot establish why players enjoyed a game.

```sh
uv run --frozen funatlas-studio --current stats
```

This validates the bundled snapshot without contacting Steam. Trace it through the [sampling method](docs/v02/data.md), [extraction and review process](docs/v03/diner/data.md), [decision log](eval/diner/depth/decisions.tsv) and [edition builder](src/funatlas/studio/depth.py). The repository includes the derived records and source locators. Rechecking the original byte spans requires the private capture.

## Connect a local agent

Use PostgreSQL 17 with pgvector in the `public` schema. The default connection is `postgresql:///funatlas` with peer authentication. Set `FUNATLAS_DB` to override it. The installer needs permission to create a schema.

<details>
<summary>Start a dedicated database with Docker Compose</summary>

Set `FUNATLAS_ADMIN_PASSWORD` and `PGPASSWORD` to different local secrets before the first run. The [Compose service](compose.yaml) maps the database to IPv4 loopback. Keep `PGPASSWORD` available to the application.

```sh
make db
export FUNATLAS_DB=postgresql://funatlas@127.0.0.1:55432/funatlas
```

</details>

```sh
make studio-install
uv run --frozen funatlas-studio --current browse --depth focus --limit 3
```

The installer downloads a pinned multilingual E5 search encoder. Use `make studio-lexical` for text-only retrieval. In the [retrieval evaluation](docs/v03/diner/report.md#data-and-retrieval), adding conversation context put the target source in the top five for 11 of 12 follow-ups, up from 5 with vector search alone. These are small, project-specific tests.

Use [`.mcp.json`](.mcp.json) with a compatible client or launch `uv run --offline --frozen funatlas-mcp` over stdio from the repository root. The `--offline` flag applies to uv. Hosted model calls still use the network.

| Task | Tools | Access |
| --- | --- | --- |
| Find and inspect precedents | `browse_games`, `find_examples`, `inspect_evidence` | Local evidence edition |
| Check a rule under explicit assumptions | `compare_openings`, `trace_turn`, `analyze_refresh`, `bound_observation` | Local calculations |
| Ask a question and challenge the answer | `consult_design` | Hosted DeepSeek Flash, metered |
| Test one approved game | `start_playtest`, `playtest_report`, `find_recovery` | [Separate playtest server](docs/v03/diner/reproduce.md#authorize-one-private-game), metered play and offline recovery search |

Try asking *“How can I show what both cats will eat before the player taps?”* Then add *“Each card is only 73 pixels wide. Which information belongs on the bowls?”* Keep both turns in one session. The [dialogue engine](src/funatlas/studio/engine.py) uses [contextual retrieval](src/funatlas/studio/design_search.py) to ground its reply. Inspect the cited record before applying the advice.

## Run the private web studio

After installing the database edition, run `make studio-quick` and open [127.0.0.1:8866](http://127.0.0.1:8866/). The server binds to loopback and assumes a trusted host. For remote access, use [SSH port forwarding](docs/v03/diner/reproduce.md#metered-work). Hosted votes go to a private SQLite inbox outside the checkout.

For live consultation, provide `DEEPSEEK_API_KEY` to the trusted MCP process or run `uv run --frozen python -m scripts.studio.workbench --quick --live` with the key in its environment. Design questions send project context and selected evidence to DeepSeek. An authorized playtest sends game observations. Keep secrets out of prompts and configuration files.

## Verify the results

| Command | What it checks |
| --- | --- |
| `make test` | Formatting, lint, types, archived study checks and offline tests |
| `make verify` | Studio tests including disposable PostgreSQL schemas and the cached encoder |
| `make studio-browsers` then `make studio-quick-qa` | Chromium interactions, votes, retry handling and replays using a disposable inbox |
| `make studio-quick-release` | Verify the browser records against both viewer builds and export a source archive, report and playable HTML under `.cache/studio/` |

Browser checks use Node.js 22 and Playwright. Sandboxed game runs require Linux user namespaces and Bubblewrap. See the [reproduction guide](docs/v03/diner/reproduce.md) and [single-round checks](docs/v03/quick/report.md#reproduce-without-model-calls).

The tests cover all 1,024 possible five-move sequences in each game. They also caught a [reviewer error](docs/v03/quick/slot-2/decision-check.json) that confused a losing action with a disabled one. Automated tests can verify transitions. Enjoyment remains a question for human players.

## Project status

FunAtlas v0.3 is a research prototype. The [earlier study](docs/v03/diner/report.md), [Wispwood runs](docs/v03/report.md) and [design experiments](docs/v02/design.md) document separate trials. Raw review bodies, real ballots, credentials and model weights are excluded. No project license has been selected. Third-party materials retain their respective rights.
