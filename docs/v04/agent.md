# Connect a game-making agent

Consider a tabletop game with 30 seconds per turn. A five-second dice animation blocks all input. Should those five seconds count against the player?

A maker can look up a comparable interaction, ask what transfers, then challenge the suggestion with a constraint. In this example the online match must advance after precisely 30 seconds. A useful design change has to fit that deadline. An agent can reject advice and implement its own alternative.

## Run a small client

Both `funatlas-studio` and `funatlas-mcp` default to v0.4. Set `FUNATLAS_EDITION=v03` to run an earlier design session. For one CLI invocation `--v04` and `--v03` take priority over the environment. The older names `--expanded` and `--current` still select v0.4 and v0.3 respectively. Use `--pilot` and `funatlas-mcp-pilot` to reproduce v0.2. Its `ask`, `tickets` and `review` commands require the explicit flag. Use `chat --live` or `consult_design` for a new conversation.

Without setting up PostgreSQL, `uv run --frozen funatlas-studio --expanded stats --by-genre` shows how many titles have evidence in each group. `with_players` counts titles. `players` counts individual player records. `both` counts titles with a player record and a dated developer change. `with_notes` includes games with only Wikipedia rules. Store leads are separate.

Use `uv run --frozen funatlas-studio --expanded stats --by-topic players` to find a useful starting point for a mechanic. For example, look up `games_by_topic.recovery.puzzle` for player accounts of recovery in puzzle games. With the index installed, `uv run --frozen funatlas-studio --expanded browse --genre puzzle --channel players --topic recovery` returns the corresponding titles. In MCP, pass the same three filters to `browse_games`. Follow the returned `matched_keys` to inspect specific records. Each matching record must meet both the topic and source filters.

For a question about recent play, look at `players_in_cutoff_year` and `with_players_in_cutoff_year`. They count posts and titles from January 1 UTC through the edition cutoff, using the original publication time. The filters in the offline explorer use the same dates. `reviews_early_access` and `discussions_demo_or_prototype` count flagged records across all years. An unmarked record can still describe an earlier build.

If a designer asks *when* an interaction caused trouble, try the following `browse_games` arguments. The result includes only accounts with both optional fields. Read the complete statement and its limitations. A [test of shortened phrases](quality.md#can-a-maker-read-two-phrases-in-isolation) found that even a copied phrase can turn a goal into an apparent result. Removing `player_detail` can recover useful examples that lack separate fields.

```json
{"filters":{"genre":"puzzle","channel":"players","player_detail":"condition_and_response","limit":3}}
```

The equivalent CLI option is `--player-detail condition_and_response`. Set it to `condition` or `response` for one field. To compare scope by genre, inspect `accounts_with_condition_and_response` and `games_with_condition_and_response` in `stats --by-genre`.

Start with the [installation instructions](../../STUDIO.md#connect-a-local-agent) and the expanded index. Check each component separately.

| Command | What it verifies | Provider requests |
| --- | --- | --- |
| `uv run --frozen funatlas stats` | Loads the selected dataset and recomputes coverage without PostgreSQL. | None |
| `make doctor` | Opens the selected PostgreSQL edition read-only, verifies its index, loads any required encoder and checks the current process's Flash configuration. | None |
| `make example` | Launches a fresh MCP server and uses three local tools on one source. | None |
| `uv run --offline --frozen python -m scripts.studio.agent_example --live` | Adds two actual hosted turns and requires provider receipts for both. | Metered |

In the diagnostic output, `configured_unverified` means the process can see a key and the local ceiling has some room. The key might be invalid, the provider account might lack credit or a particular request might need more headroom. `daily_limit` reflects the [conservative local meter](costs.md), including outstanding reservations. `meter_error` indicates an unreadable meter or invalid setting. A blank or missing key yields `missing_key`. Run the check in the same environment that will launch MCP. A desktop client may pass fewer environment variables than a shell.

The [Python client](../../scripts/studio/agent_example.py) and private server communicate over standard input and output. There is no browser or web port. The default run checks the bundled v0.4 edition and prints a single JSON result. It works with either the lexical or the vector installation. The sample excludes private projects. When using the [approved update schema](updates.md#use-the-two-historical-updates), run `uv run --offline --frozen python -m scripts.studio.agent_example --selected-update` to forward the matching archive path. Hosted questions still require `--live`.

| Call | What to look for |
| --- | --- |
| `browse_games` | Find Catan Universe, Steam AppID 544730. Use `matched_sources` for the record count per channel under the current filters. |
| `find_examples` | Search that game for a reaction to rolling. A source key identifies a particular record within the edition. |
| `inspect_evidence` | The overall review recommends the game. The reaction to a blocked roll while the timer runs is negative. Inspect its date, scope and source. |

That account describes one player's experience. It supports investigating time lost during forced waits. It supplies no preferred animation length or estimate of how many players share the complaint. A player may dislike a delay in one game and enjoy anticipation in another.

For new Steam and discussion records, read the optional [screening details](data.md#trace-the-checks) before transferring a reaction. A disputed or unsupported appraisal has no usable polarity. The agent can still investigate the described interaction, ask what the player was trying to achieve and propose competing explanations. The assessment names and final request hash connect the response to the published audit. Earlier editions, Wikipedia and operator updates follow separate procedures.

### Optional hosted conversation

Provide `DEEPSEEK_API_KEY` in the trusted server environment and run the client with `--live`. This adds two metered `consult_design` calls in the same session. A consultation can use several provider requests. Each call sends the relevant game context, recent turns and selected evidence to DeepSeek Flash. The example uses public text only. The [meter](costs.md) enforces a local daily limit. Keep credentials out of the repository and the maker's prompts.

```sh
uv run --offline --frozen python -m scripts.studio.agent_example --live
```

The `--offline` option controls package installation. The example's `--live` flag separately authorizes network access. Inspect `provider_stages`, `grounding` and `cited` in the output. The example fails if a consultation returns no provider receipts. A valid receipt says a provider answered. It gives no assurance that a proposal respects the brief.

Read both `contrast.prediction` and `contrast.rival_prediction` before accepting a proposal. With a fixed 30-second deadline and a five-second lock, 25 seconds remain playable. A [development run](../../eval/v04/dialogue/constraints/checked/example.json) correctly calculated the playable time in the answer yet claimed a loss of 25 seconds in its rival prediction. Reject this comparison. `rejected_conditions` shows objections that the automated check raised. An empty list cannot rule out an error like this one.

## Use your own MCP host

Launch `uv run --offline --frozen funatlas-mcp` from the checkout. The [configuration file](../../.mcp.studio.json) contains the equivalent command for clients that accept it. For a host that starts processes elsewhere, use an absolute path to the installed `funatlas-mcp` executable and set `FUNATLAS_CACHE` to the absolute encoder cache directory. Let the trusted launcher supply any necessary database credentials and model key. Never expose those credentials through game code or an untrusted build.

Use one stdio session for a conversation. Set `new_project` on a new brief. The [dialogue guide](engine.md) explains filters, retrieved records, competing explanations, missing evidence and which facts can carry across turns. Use `inspect_evidence` with the returned edition and at most eight keys. A key copied from another edition can point to a missing or superseded record.

### A useful instruction for a maker

> Before changing a rule, state the player's decision, the observed behavior and any fixed constraints. When a precedent would help, ask FunAtlas for a design option, an alternative explanation and a test. Inspect the cited source, including its build and limits. If the answer violates a constraint, challenge it in the same conversation. Accept, modify or reject the advice and record why. After a change, test the reachable states and note what still needs a person to judge.

### Separate permissions

| Need | Grant |
| --- | --- |
| Browse, compare reactions or inspect dated changes | Read access to the installed index. No model key. |
| Discuss a design | A key for the server process. The maker chooses when to ask. |
| Attach an observation for future sessions | [A named project and an operator's review](feedback.md). Sharing with the hosted writer is a separate decision. |
| Play a build | [A specific runtime export](playtest.md) and the separate playtest service. The ordinary design server cannot open arbitrary games. |
| Change the common dataset | [An operator-approved edition](updates.md). The maker has no tool that can publish a shared correction. |

The caller controls which tools are available. A standard MCP client can access the local library without a game engine, source checkout of a game or permission to execute it. The browser player currently supports a bounded class of turn-based HTML games with a public state adapter. An arbitrary native executable is outside its scope.
