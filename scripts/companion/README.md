# Connect a game maker

Use the source checkout with [uv](https://docs.astral.sh/uv/) and Python 3.13. These commands run from the repository root. The first run installs the locked dependencies. Normal reference queries use the included data and SQLite FTS5 in memory. They need no server account, PostgreSQL, GPU or API key.

## Try a question in a terminal

```sh
uv run --frozen python -m scripts.companion.ask
uv run --frozen python -m scripts.companion.ask \
  "How can the first hint leave a puzzle for the player to solve?" \
  --genre puzzle --role player --terms "hints reveal solution"
uv run --frozen python -m scripts.companion.ask \
  --challenge 3 "This account leaves the number of fields unspecified."
```

The sample uses a real MCP client with temporary storage. In *Rusty's Retirement* one player said automatic sowing freed up time to plan. Another said they could leave the game running until it finished. Look at the dates. Those players may have had different builds, goals or farms. The third command inspects the third match, withholds it from this session and runs the search again. Add `--json` for the full exchange.

## Configure MCP over stdio

Run `uv sync --frozen` once. In your client, register this server with the absolute path to your checkout. Leave the project, browser and hosted flags out for a first look. The server expects a client on stdin. The terminal example above is easier to use interactively.

```json
{
  "mcpServers": {
    "funatlas": {
      "command": "uv",
      "args": ["--directory", "/absolute/path/to/project_FunAtlas", "run", "--offline", "--frozen", "python", "-m", "scripts.companion"]
    }
  }
}
```

For a TOML client such as Codex CLI, the same command can be written as follows.

```toml
[mcp_servers.funatlas]
command = "uv"
args = ["--directory", "/absolute/path/to/project_FunAtlas", "run", "--offline", "--frozen", "python", "-m", "scripts.companion"]
```

Try this request in the game maker.

> My farm has one field. All crops finish together. Planting must stay automatic. Use FunAtlas to find two accounts of handing off the work. Check the source behind each one. What decision could the player still make? State an assumption and one result that would make you drop the idea.

### How the conversation works

1. Call `reference_guide` to see the active edition, question IDs, topics, groups and permissions. Try `read_design_question({"key":"automation"})` for checked pairs and an editorial test. Pass `next_offset` back as `offset` to read another page.
2. Use `find_game({"title":"Rusty's Retirement"})` when a title matters. A catalog entry can have zero references. Use one game at a time and give its Steam ID. Otherwise, describe the interaction.
3. Call `consult_design` with the question below. Keep the goal and rules in the question even when supplying shorter terms. The maker can inspect up to eight statements and select none. Give `purpose` the value `precedent` to compare a player decision across games. Its default value `change` asks for a proposed edit. A matching word is a clue. Check whether the action and the constraint really correspond.
4. Pass a selected row's `key` and `receipt` to `inspect_evidence`. It returns the source type, date, locator, evidence limits, related records and available annotations. Many player notes have no public link to an individual review. A document digest and normalized byte interval let an archive holder check the locator.
5. For a follow-up, pass the last `turn` as `previous`. Supply `scope: {}` to clear inherited filters. A new question without `previous` starts its own search. Restate important constraints. Follow-ups carry a search context, and hosted requests never include prior messages automatically.
6. To challenge a specific record use `challenge_reference`. The result identifies the withheld key and contains a fresh local answer under `reconsider`. The objection needs at least eight characters. Check the new result even if the search is empty.

```json
{
  "question": "What work is still worth doing after planting becomes automatic?",
  "search_terms": "automatic sowing planning",
  "scope": {"app": 2666510},
  "limit": 4
}
```

```json
{
  "challenge": {
    "turn": "<turn from consult_design>",
    "key": "<a key in that turn>",
    "category": "scope",
    "observation": "My prototype has one field. This account leaves that detail open."
  }
}
```

Available scope filters combine. Use `role` for player, rule or developer, `genre` for one primary group, `topic` or `tradeoff` for one editorial category and `detail` for a structured condition, response or condition_and_response. English statements are indexed. Editorial prompts help organize a discussion and never count as player evidence. See [why these retrieval choices were made](../../research/companion/engine.md).

## Remember a private design decision

Append `--project orchard` to the launch arguments. Use a different short lowercase slug per project. The service uses owner-only files under `~/.local/share/funatlas/projects` unless the operator supplies `--root`. The storage is local SQLite. Protect the account, directory and backups. A connected client can see the project's brief and decisions.

1. Read `project_history`. Call `set_project_brief` with its current `revision` and a `brief` containing a `goal`, a list of `rules` and optionally an `observation`. Changing a brief retires earlier advice.
2. Consult again. Send `record_decision` a current `turn` and a `decision` with `change`, `rationale`, `test`, `reconsider_if` and an optional list of `references` from that turn. A stale write is rejected. Read the current revision and reconsider the proposal.
3. After editing or retesting the game, call `project_history` with `revisit` set to an earlier proposal ID. Read the original test and any change in scope. Make a fresh consultation. A new decision can include `reflection` with `previous`, `action` (keep, revise, drop or unresolved), a `reason` and optionally the current `report` ID. The conclusion remains a maker's hypothesis.
4. A disputed note goes to a private queue. A trusted operator can review it from a terminal. No MCP approval tool is exposed. The queue supports dismiss, exclude, attach and withdraw. An attached observation requires `--share` to reach the client. Withdrawing an exclusion restores visibility. It cannot silently restore an old proposal.

```sh
uv run --frozen python -m scripts.companion.operator reviews --project orchard --history
uv run --frozen python -m scripts.companion.operator review --project orchard ID STEP exclude
```

Replace ID and STEP with the current queue receipt. The same review has no effect in another project. User feedback never changes what an archived player said.

## Optional model and search settings

- The maker can reason over the returned material with its own model. A separate DeepSeek Flash draft costs money and requires both `--hosted` at launch and `send_to_flash: true` on that question. Supply `DEEPSEEK_API_KEY` only in the server's environment. Never put credentials in a committed configuration.
- Send only a public question. The writer gets the full question and up to eight screened statements with temporary labels, game names, source roles and dates. It sees no automatic transcript, project memory, browser report or operator update. The client itself may transmit anything it reads. Check its data handling before sharing private material. Treat all examples and model outputs as untrusted text.
- With `purpose: "precedent"`, a hosted draft can choose one of the returned notes. The service fills `writer.observation` from the selected record. The model writes only the comparison, an important difference, a local test and the result that would overturn it. Treat those fields as hypotheses. It can explicitly decline. Read the original note before relying on a proposed parallel.
- A missing match sends no hosted request. A change draft includes the model, request digest, usage and the keys the model declared it used. It can cite none. The [real exchange](../../research/companion/hosted.json) includes a local challenge. The default local Flash ceiling is CNY 1.30 per UTC day. The operator can set `FUNATLAS_DAILY_CNY` as a decimal amount. The meter under `~/.local/share/funatlas/engine` uses a dated peak estimate, holds uncertain calls and stores request hashes. Check actual charges with the provider.
- An optional multilingual E5 encoder runs on CPU. It generates vectors only. With the [verified encoder files](../../src/funatlas/encoder_assets.py) in `.cache/models`, run `uv run --frozen python -m scripts.companion.semantic --out .cache/companion.f32` and add `--vectors .cache/companion.f32`. Rebuild after changing editions. The [known-pair test](../../research/companion/engine.md) found little reason to require this step.

## Playtest a build

Use Linux with working unprivileged namespaces, Bubblewrap (`bwrap`), a standalone Node.js 22 or later binary, npm and the Chromium runtime libraries. Some distribution builds of Node rely on JavaScript files outside the sandbox. The standard standalone binary avoids that dependency. `make studio-browsers` installs locked Playwright and the matching browser. Run from the checkout as a regular user. The reference tools and playable demo work without this setup.

```sh
make studio-browsers
uv run --frozen python -m scripts.companion.playtest --example \
  --goal last_chance --start poppy poppy poppy --out .cache/honey-report
```

Open `.cache/honey-report/index.html` locally. The private folder includes structured results and checksums. Choose a fresh folder for each run. The example spoils one solution to Honey Hop.

For an agent, add `--game /absolute/path/to/my-game --project orchard --starts 6 --depth 8` to the server arguments. Use one dedicated runtime folder with `index.html` and files under `assets/`. Keep secrets and other projects outside. Only a fixed set of static runtime extensions is accepted. See the [file rules](../studio/game_player.py) and [browser protocol](../../research/companion/playtest.md). Use an original, trusted, deterministic turn-based game.

A minimal adapter returns the current values from the same state that drives the interface. List only enabled legal choices. Give every visible action an accessible button with a matching `data-action` value. End with no actions.

```js
window.gameQA = {
  state() {
    return {
      stage: 1,
      turn: game.history.length,
      phase: game.phase,
      actions: game.phase === "play" ? game.legalMoves() : [],
      meters: { energy: game.energy }
    }
  }
}
```

A `<span data-meter="energy">` containing the number lets the browser compare it to the declared balance. A button can also carry `data-next-phase="won"` when the UI predicts that outcome. Read the URL's `seed` parameter for any seeded randomness. See the [working adapter](../../research/companion/maker/game/assets/ui.js).

- Call `playtest_game({})` for broad coverage. The operator sets the seed, width, height and limits. The default is six distinct routes of up to eight actions. Each route runs twice in fresh contexts. Limits are 32 routes and 24 actions.
- To examine a particular loss, supply a complete list of button IDs in `start` and use `goal: "last_chance"`. A proof requires a winning continuation and an exhaustive check of the failing continuation. Incomplete branches remain open.
- After editing, supply only `compare_to` with the previous report ID to repeat those actions. Use the same viewport, seed, browser and limits. Check the semantics of a reused ID. Run broad coverage again to explore new branches.
- For files without an MCP client, replace `--example` above with `--game /absolute/path/to/my-game --project orchard`. A later run can pass `--compare-to REPORT_ID` and a fresh output path. Omit `--start` and `--goal` on the retest.

Read `observed` first. A partial report covers the listed routes. A withdrawn report cannot support a positive finding. Confirm predictions, the adapter and animation timing before attributing an issue to the game. The interpretation, competing explanation and related examples suggest a follow-up. Only a player can tell you how the experience felt.

## Update the shared references deliberately

The checked release runs offline. It never polls Steam. The following are **optional operator steps** that use the network and can incur API charges. The live capture reads a recent sample of Steam reviews and announcements. It cannot guarantee complete history or detect every edit. The current updater does not refresh wiki revisions or forum posts. Retain private originals only in the restricted work folder.

1. Inspect the parent with `uv run --frozen python -m scripts.companion.operator status`. For a child parent add `--update /path/to/parent.json` before the subcommand throughout.
2. Use `capture --live --private PRIVATE --apps APP_ID`. Give the operation a fresh owner-only directory outside the checkout. Resume a partial operation with the identical scope. A fixed past Unix timestamp can be supplied via `--through`.
3. Use `stage --private PRIVATE` to replay cached extraction. Adding `--live` permits new metered processing with Flash. Review the evidence, dates, unsupported statements and conflicts. A selector can omit specific keys with `--exclude`. Keep the printed digest of the reviewed selection. No new qualifying rows means the parent stays active.
4. Use `approve --private PRIVATE --expected DIGEST --directory EDITIONS` to recompute and check the exact bytes. Launch the server with `--update` and the printed child file path. Omit the flag to return to the base, or choose a known parent. Use a fresh vector file for the selected branch. Project proposals from other editions become historical.

The [export](export.py) accepts the checked base only. Private branches, objections, playtests, votes and decisions stay out of release tables. See [data quality](../../research/companion/quality.md) and [the test record](../../research/companion/validation.md) for the limits of this workflow.
