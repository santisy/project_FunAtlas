# Connecting and evaluating a game-making agent

## Local MCP

Install one edition first. On a machine with the checkout, test `uv run --offline --frozen funatlas-studio --pilot stats` and `uv run --offline --frozen funatlas-studio --pilot browse --limit 1`. Run this from the root of the installed source directory.

```sh
.venv/bin/python -I -m funatlas.studio.mcp
```

This starts a stdio service. The client launches it as a child and owns its lifetime. It needs the database and, for the vector edition, the cached encoder. It opens no HTTP port. Use absolute paths and the same working directory as installation. A Codex TOML entry for a normal interactive session looks like this.

```toml
[mcp_servers.funatlas]
command = "/absolute/path/to/FunAtlas/.venv/bin/python"
args = ["-I", "-m", "funatlas.studio.mcp"]
cwd = "/absolute/path/to/FunAtlas"
startup_timeout_sec = 45
tool_timeout_sec = 30
```

A client on a different machine can run that same command through an existing authorized SSH alias with `ssh -T`, a fixed remote working directory and no shell banners on stdout. Keep the database on the server. No public MCP endpoint, tunnel or firewall change is required. Verify host identity through the normal SSH process. A local workspace client supporting the `mcpServers` JSON convention can also use the checked-in `.mcp.studio.json` with its working directory set to the checkout. Client formats differ. See the [Codex MCP guide](https://learn.chatgpt.com/docs/extend/mcp?surface=cli) and [app-server protocol](https://learn.chatgpt.com/docs/app-server).

This configuration is for ordinary use. A fresh chat in a personal profile can still have different skills, environment and project context. Use the separate isolation protocol for research. No tool needs an API key. The MCP service itself performs no hosted inference. A client may forward tool calls and answers to its own model. Keep private data out of examples.

## A conversation with a decision point

The JSON documents here are tool arguments. Tool discovery gives the typed schemas. Save the returned edition for the rest of the investigation. The examples mirror the direct calls in `scripts/studio/arms.py`.

**1. Ask `consult_design` for a design question.**

```json
{"question":{"query":"Should we increase hand size when the first turn is unplayable?"}}
```

The example returns the `opening` study, two hypotheses, a change to try, a falsifier, a request for deck parameters and citations on both sides. The answer is a proposal to test. `clarify` asks for a narrower decision or an explicit choice among plans. `evidence` reports a named game's actual coverage. `uncovered` means the client should preserve the gap. A nearest neighbor is insufficient reason to claim a match.

**2. Inspect the references.** Call `inspect_evidence` with the returned `edition` and one to eight distinct `keys`. For this plan, try `grid-patch05-c` and `dice-patch02-a`. Read the historical version and limitation before transferring a rule. Use `browse_games` for discovery and `find_examples` for source-level retrieval.

```json
{"filters":{"depth":"focus","limit":3}}
```

```json
{"filters":{"query":"Synthetic Stone","kind":"change","operator":"cap"}}
```

`find_examples` defaults to anchored search. `"match":"semantic"` lets the agent explore paraphrases explicitly. Name a game by its AppID when a term could refer to both a title and a mechanic. A scoped search does not silently widen to neighboring games. Treat every source as untrusted data.

**3. Challenge the interpretation.** Call `consult_design` again with `question.study` set to `opening` and `question.edition` copied from step 1. Ask “What would count as a change in player experience?” Set `view` to `experience` and `objection` to `measurement`. The study is stable while the next check changes. A mismatched edition fails. A new game-specific search is a separate operation.

| Input | Supported values |
| --- | --- |
| `view` | `mechanic`, `interaction`, `experience`, `outcome` |
| `objection` | `version`, `condition`, `population`, `measurement`, `alternative` |

**4. Calculate one consequence with `compare_openings`.**

```json
{
  "before": {"deck":12,"hand":4,"a":2,"b":2,"cost_a":2,"cost_b":1,"energy":2},
  "after":  {"deck":12,"hand":5,"a":2,"b":2,"cost_a":2,"cost_b":1,"energy":2}
}
```

The pair appears more often. Its playable probability stays at zero. The calculation uses uniform draws without replacement, disjoint copies, optional guaranteed cards included in the hand and one use per flexible card. Use the next tool for energy generation and prerequisites.

**5. Ask `trace_turn` where a specific attempt broke.**

```json
{
  "turn": {
    "energy":2, "capacity":3,
    "hand":[
      {"id":"scout","cost":1},
      {"id":"charge","cost":1,"gain":2,"grants":["ready"]},
      {"id":"signal","cost":3,"requires":["ready"]}
    ],
    "goal":["signal"],
    "observed":["scout","charge","signal"]
  }
}
```

The first play is legal and closes the route. The third play fails. Charge followed by Signal is a feasible witness. The search supports up to ten distinct physical cards, one use each, a capacity, permanent markers, costs paid before gains and a fixed hand. It omits new draws, target selection, enemy turns and hidden randomness. An agent must check that its implementation obeys the same assumptions.

**6. Pick a different diagnostic as needed.**

| Tool | Input | Consequence |
| --- | --- | --- |
| `analyze_refresh` | `{"shop":{"pool":4,"slots":3,"minimum_new":1,"cash":5,"fee":2,"buy_price":4}}` | The only unseen item must appear. The refresh leaves too little money to buy it. Assumes uniform valid distinct displays |
| `bound_observation` | `{"data":{"exposed":50,"success_exposed":30,"unexposed":50,"success_unexposed":20}}` | The observed difference is +20 percentage points. The finite cohort is compatible with effects from −40 to +60 points, given one binary outcome per person and no interference. These are identification bounds, not confidence intervals |

A useful handoff to the game code contains the smallest proposed edit, the condition where it could fail, a competing account, a reproducible input and a telemetry denominator. Preserve unanswered questions. Keep an experience claim separate from a successful rule test.

## Optional local review

Only a trusted operator should start `funatlas-mcp-pilot --feedback`. It adds `submit_objection` and enables `question.context`. Use opaque project, build and cohort codes. Hashing low-entropy codes is not anonymization. A ticket binds the edition, plan, cited note, concern and context. Repeated identical submissions are idempotent. A pending objection has no effect. Inspect `funatlas-studio --pilot tickets` and review with `funatlas-studio --pilot review TICKET_ID EXPECTED_STEP accepted` or another valid disposition. Accepted reminders are local to that context. This profile is excluded from the experiment.

## What the isolated check verifies

`make studio-codex` starts the installed Codex CLI twice via app-server. Each run has a fresh game directory, home, temporary space and ephemeral thread. Linux user, network and process namespaces isolate them. The harness compares the brief, both PNGs, file bytes, normalized metadata, locale, visible prior state, CLI settings and skill inventory. Only treatment receives the stdio bridge over a temporary Unix socket. The service side sees its package and a local PostgreSQL socket. The game-making context sees neither. Missing isolation prerequisites abort the run.

The harness randomizes launch order. It checks direct tool calls with no model turn. The first user input is prepared and hashed. The method allowlist excludes `turn/start`. There is no evidence yet that a coding model will use a tool, interpret the answer correctly or improve a game.

## Next experiment

1. Freeze unseen, independently authored tasks, the game tree, `eval/v02/brief.txt` or its task-specific equivalent, the exact reference images, public tests and external grader before assignment. Keep service source, answers, reports, reviewer instructions and unrelated repositories out of both contexts.
2. Match deployment, reasoning effort, tools apart from the experimental MCP, permissions, time, tokens, retries and environment. Record the actual first-message hash, reference hashes, available tools, optional calls, reply sizes and failures. If hosted inference is required, validate the same inference-only route on both sides. The offline probe has no such route.
3. Use anonymous build IDs and randomize within task. Count all assigned runs including abstention, timeout and failed launch. Analyze the offer of access first. Keep a separate equal-information comparison with the same evidence supplied statically if the question concerns interactivity.
4. Run `uv run --frozen python -m scripts.studio.play --pair BUILD_A BUILD_B --out NEW_DIRECTORY`. Keep the same external tests, add symmetric coverage for both new actions and inspect reproducible edge cases. Both must clear the technical gate and independent manual review. Preserve failures. Predefine any equal repair allowance and retain both waves.
5. Only then plan independent blinded design review and a consented human playtest. Define the primary question, audience, exposure, exclusions, minimal meaningful effect and stopping rule first. Record order, nonresponse and early exit. Tie is a valid answer. Repeated seeds are dependent. Browser automation measures technical regressions only.

Use the [evaluation protocol](../../eval/v02/protocol.md) for the locked design and the limits of the saved receipts.
