# A local MCP profile for testing a design change

This guide covers the experimental `funatlas_lab` server. Its commands and tool names belong to the [Decision Lab study](../README.md). For the current game design library, see the [FunAtlas setup guide](https://github.com/santisy/project_FunAtlas/blob/main/scripts/companion/README.md).

**One project, one process, one brief at a time.** A coding agent can inspect released notes and source locations, distinguish rules from player reactions, and specify an observation that would overturn a proposal. The maker supplies the formal rule, build identity and observations. The lab checks what follows from these inputs. It cannot infer the true rules from free text, authenticate a caller's playtest or estimate player enjoyment.

## Try it in a minute

Use a Linux or macOS checkout or the extracted packet. Run all commands in the directory containing `pyproject.toml`. The exercised environment used Python 3.13 on Linux. The research profile is a source module outside the installed wheel. The root must be available as the working directory. Keep the package's `src`, `eval` and `research` trees together.

```sh
uv sync --frozen --python 3.13
source .venv/bin/activate
python -m research.decision_evidence.lab.walkthrough
python -m research.decision_evidence.timing.walkthrough
python -m research.decision_evidence.probes.walkthrough --game neighbors --path 11211
python -m research.decision_evidence.memory.walkthrough
python -m research.decision_evidence.lab --linked --app 2666510
python -m research.decision_evidence.lab --query "order terminal" --with-context
python -m research.decision_evidence.lab --open g3561900-na32223925c192b-073a717fbc
```

The first installation may download dependencies. After that, these examples run without a model, remote service, game source, listening port, database credentials or external requests. The [small client](walkthrough.py) submits seven hypothetical states. The first response asks about the plot's condition. An empty plot calls for planting. A growing crop calls for waiting. This verifies MCP transport and reasoning on a finite table. A real caller must get those observations from the project. The [second client](../timing/walkthrough.py) submits recorded game observations, identifies the latest possible recovery of a loss and confirms the alternative winning route via MCP. The [single-run client](../probes/README.md) begins with one loss and asks which additional play can establish a minimal change. The [repeat client](../memory/README.md) compares isolated questions with a session that reuses earlier observations.

Use `--role player`, `--role developer` or `--role rule` for one kind of record. `--with-context` restricts the search to the 24 reviewed additions. It ranks on the released statements. `--linked` has its own group search with `--query`, `--app`, `--genre`, `--related-to`, `--limit` and `--offset`. An empty search can reflect the index or a filter. It cannot show that an interaction has never occurred.

## Connect a maker

The local server command is `python -m research.decision_evidence.lab --linked --clarify`. With no search action it waits on standard input. Give an MCP client the absolute Python path from this environment and set its working directory to the package root. An illustrative TOML entry follows. Substitute the actual absolute paths. No global client config change is necessary for the included examples.

```toml
[mcp_servers.funatlas_lab]
command = "/absolute/path/FunAtlas-Decision-Lab/.venv/bin/python"
args = ["-m", "research.decision_evidence.lab", "--linked", "--clarify"]
cwd = "/absolute/path/FunAtlas-Decision-Lab"
startup_timeout_sec = 60
tool_timeout_sec = 120
```

This example starts 11 local tools. For a complete local profile replace `--clarify` with `--series` (15 tools). Each level includes the tools of the preceding level. Use `--outcomes` for outcome comparisons (12), `--timing` for a full loss report (13), `--probe` for choosing the next replay (14) or `--series` to reuse observations within one revision (15). Keep `--linked` for the two source connection tools. The first call that uses the library loads the edition and indexes statements in memory. Startup and search can take several seconds. Use a separate client process per project. Avoid sharing a session across users. The server refuses a configured `FUNATLAS_PROJECT` or `FUNATLAS_UPDATE`. A new process starts without previous briefs, objections or reports. This profile does not write to the edition or the production feedback queue. The pinned repository documents [separate, opt-in project feedback](https://github.com/santisy/project_FunAtlas/blob/1cdeca1301c337be0721382be0194eb655cef9a7/docs/v04/feedback.md).

**Example prompt for a coding agent connected to Decision Lab**

> I want a worker to plant automatically without erasing the last crop or taking away the choice of what to grow. Keep these constraints fixed. Look for accounts with different outcomes, state where the analogy breaks, and give me one observable result that would make you reject your proposal. Use invented states only as labeled examples. Ask for missing observations before claiming a test passed.

| Tool | Argument key | Use |
|---|---|---|
| `set_design_brief` | `request` | Pin project, build, question and rules. Replace only with the previous revision. |
| `find_design_sources` | `request` | Search the 18,924 notes in the [lab selection](../README.md#source-inventory). Keep dates, roles and scope. |
| `open_design_source` | `source` | Resolve a key or the entire locator, retaining its receipt. |
| `find_rule_experiences` ¹ | `request` | Get all visible companion accounts under a matched rule, even when only one matched. |
| `check_design_change` | `submission` | Compare candidate and baseline on identical stated inputs. Show a failing event or missing case. |
| `check_linked_change` ¹ | `change` | Require a connection receipt and both opened sources for each connection. |
| `analyze_decision_paths` | `tree` | Determine reachability under a fixed goal and declared action menus. |
| `clarify_playtest_decision` ² | `question` | Ask a decision-relevant follow-up or mark uncertainty. |
| `compare_plan_outcomes` ³ | `comparison` | Compare what is attainable after each move under one or two explicit objectives. |
| `diagnose_playtest_loss` ⁴ | `attempt` | Find the last recoverable decision, verify the progress cue and test for incompatible requirements. |
| `plan_playtest_replay` ⁵ | `request` | Starting from one loss, propose another replay or return a witness and any provable bounds. |
| `manage_playtest_series` ⁶ | `request` | Retain complete observations for repeated questions on one build, reset and goal. Inspect or withdraw them. |
| `challenge_design_source` | `challenge` | Exclude one opened source and withhold affected proposals. |
| `read_design_check` | `name` | Reevaluate dependencies before reusing a proposal. |
| `design_review_status` | none | List the active revision, exclusions and checks. |

¹ Requires `--linked`. The remaining numbers show the first level at which a tool appears. ² `--clarify`. ³ `--outcomes`. ⁴ `--timing`. ⁵ `--probe`. ⁶ `--series`. See [comparing outcomes](../outcomes/README.md) and [diagnosing a loss](../timing/README.md) for replayable inputs, refusal cases and limits. All input and output schemas are available through MCP tool discovery. See [the base transcript](../evidence/mcp-lexical.json), [farm example](../evidence/mcp-linked.json) and [clarification log](../evidence/mcp-questions.json) for complete arguments and results. The large tree is replaced by its digest and node count in the last log. [The acceptance client](../questions/acceptance.py) reconstructs it. Deliberate refusal tests record an error flag without server internals.

## A counterexample in two calls

Send this JSON as the arguments to `set_design_brief`. Names use lower-case letters, digits and hyphens, starting with a letter.

```json
{
  "request": {
    "brief": {
      "project": "orchard",
      "build": "first",
      "question": "May the worker sow now?",
      "rules": [{
        "name": "keep-crop",
        "text": "The worker must preserve every standing crop.",
        "event": "sow",
        "expect": {"field": "kept", "op": "eq", "value": {"given": "standing"}},
        "required": ["one-left"]
      }]
    }
  }
}
```

Copy the returned `revision` into the next arguments for `check_design_change`. This example needs no external reference.

```json
{
  "submission": {
    "revision": "REPLACE_WITH_RETURNED_REVISION",
    "idea": {
      "name": "replace",
      "change": "Clear the plot whenever the worker arrives.",
      "prediction": "No crop will be lost.",
      "reverse_if": "A plot loses its last standing crop."
    },
    "examples": {
      "origin": "hypothetical",
      "observations": [{
        "case": "one-left",
        "event": "sow",
        "given": {"standing": {"value": 1, "unit": "crops"}},
        "baseline": {"kept": {"value": 1, "unit": "crops"}},
        "candidate": {"kept": {"value": 0, "unit": "crops"}}
      }]
    }
  }
}
```

The report returns `counterexample`. In `checks.rules[0].example` the baseline keeps the one remaining crop and the proposed change keeps zero. This contradicts the stated rule in the hypothetical input. No game ran during this test. For a replacement of the same idea, include the old receipt in `submission.replaces`. A different brief needs `request.previous`. Its revision invalidates old tests. Rechecking a withheld hypothesis requires a new submission or a new session with separately justified dependencies.

## Interpret the output

* Supply up to 16 rules and 96 paired cases. Use `eq` or `ne` for tokens and booleans. Ordered comparisons need safe integers and identical units. Use a `given` reference for a value on the shared input. A rule can also have up to eight `when` predicates and 24 required case names. An unsupported rule can remain as text.
* At rule level, distinguish `breach`, `incomplete`, `unmodeled`, `untriggered` and `within_sample`. A measured breach remains visible even with other gaps. A missing baseline leaves the prior result unknown. A sample can pass on the candidate side alone. An unmeasured criterion blocks a fully passing suggestion. A report cannot establish that an untested situation works.
* Label inputs `hypothetical`, `maker_report` or `replay_reference`. The last requires an artifact SHA-256. No tool loads paths or runs caller code. A matching digest binds content only. The server holds up to 24 named proposals. Opening a source is necessary for citing it. Each analogy needs an explicit parallel and a difference. Cite at most six sources per proposal and at most five distinct connections.
* For `analyze_decision_paths` supply a rooted tree of at most 2,048 positions, depth 24, with up to 24 distinct actions at any node. Use `path: []` for the root, `actions: []` for terminal states, and omit `actions` for an unobserved menu. Include known parents. At least one witnessed winning continuation establishes reachability. Closure requires every declared continuation to fail. Untried routes leave a gap. Counters are exact within the supplied tree. The caller is responsible for stable action names and complete menus.
* The clarification profile holds the four most recently submitted trees for the current revision. Pass a tree receipt, the complete unordered menu, known facts and up to six askable fields. Only use information a player or maker can actually observe. Never provide a path ID, hidden outcome or future action as a cue. If asked, get the real value and resubmit. A partial tree, mismatched unit, unavailable field or unseen menu can prevent an answer. [The study](../questions/README.md) measures the risk of transferring a table across builds.

* Outcome comparisons require explicit player control and a complete tree at the current revision. The caller defines the acceptable endings, units, directions and any targets. Inspect the goal counts even if the set of successful results is identical. Equal measured outcomes can hide different chances to fail.
* If only one complete play is available, use the [incremental protocol](../probes/README.md). The caller must be able to repeat the same deterministic state. A win proves that the route works. Only a separate proof can establish when a change had to occur or how few button changes suffice.
* For repeated losses, [retain observations](../memory/README.md) on one fixed scope. Supply a recording digest on each write. Read the last report again before acting. A conflict or explicit withdrawal hides all prior answers in the series. The [offline verifier](../certificates/README.md) lets the caller export the smallest sufficient set of records for a Boolean goal. This cannot authenticate recordings or detect a consistently missing action.
* For a loss, the input number starts at one. A winning path can require changing later actions. If no change to the later labels is possible, inspect `same_suffix_moves`. When supplied, a progress score is evaluated after exactly the requested number of actions or at earlier termination. The optional conjunction of up to eight requirements must agree with the observed terminal goal across the tree before it can be used for explanation.

## Optional local preparation

For repeated launches on the same edition, run the following once from the package root. The [timing study](startup.md) reports preparation cost, measured speed and equivalence tests.

```sh
python -m research.decision_evidence.lab.prepared
python -m research.decision_evidence.lab --prepared --linked --app 2666510
```

Add `--prepared` to the local stdio command to use that projection. A prepared session still rechecks its inputs, builds its own FTS5 index and starts with no private history. Keep the local file under `.cache/work/decision_evidence/lexical/` private. It contains the released text needed for index statistics even for withheld entries. The flag is incompatible with `--hybrid` and `--flash-reader`. Remove the flag to use the ordinary full validation path.

## Optional retrieval profiles

```sh
python -m research.decision_evidence.lab.prepare --fetch
python -m research.decision_evidence.lab.prepare --check
python -m research.decision_evidence.lab --hybrid --query "order terminal"
```

The first command can download the pinned multilingual E5 files and build the local matrices. It needs a writable cache. Omit `--fetch` when assets are already present. The default lexical route uses SQLite FTS5 BM25 in memory. Both modes build their index over 19,397 non-store statements. The lab’s screening rules limit which records can appear in a response. The optional hybrid route combines BM25 and E5 with reciprocal ranks, keeps up to 16 candidates and then screens. Project withdrawals and explicit constraints are applied before fusion. Post-filtering may leave fewer candidates. The linked collection uses its own BM25 or scoped search in both modes.

**Paid opt-in only.** Adding `--hybrid --flash-reader` in stdio mode exposes `review_design_sources`. This sends an explicitly public question (`query.public_question`) and up to 16 released statements with role labels to DeepSeek Flash. No automatic transmission of the brief, history, traces, user IDs or project files. Never paste private material into that field. This optional tool requires `DEEPSEEK_API_KEY`, checks the deployment and response digest, and uses the existing local usage ledger with a conservative UTC daily ceiling (`FUNATLAS_DAILY_CNY`, default CNY 1.30). A local ledger cannot cap an entire provider account. A new process resets its small request cache. An interrupted or failed request is not retried automatically in that session. The selector returns a single existing source or an abstention. It discards generated reasoning. A generated analogy cannot substitute for a source.

The [selector replay](../evidence/selector.json) used stored request receipts for 207 exact input matches, with 145 selections and 62 abstentions. Two questions failed the public field screen. One pool changed after excluding the unresolved archive span. A further six tasks have no usable question. No new selector request was made in this acceptance check. The result tests transport and prior selection parity. Relevance and advice quality were evaluated [separately](../README.md).

## Run the checks

```sh
python -m research.decision_evidence.lab.acceptance
python -m research.decision_evidence.lab.acceptance --paths
python -m research.decision_evidence.lab.linked_acceptance
python -m research.decision_evidence.questions.acceptance
python -m research.decision_evidence.outcomes.acceptance
python -m research.decision_evidence.timing.acceptance
python -m research.decision_evidence.probes.acceptance
python -m research.decision_evidence.memory.acceptance
python -m research.decision_evidence.memory.walkthrough
python -m research.decision_evidence.questions.verify
python -m research.decision_evidence.questions.stress
python -m pytest -q research/decision_evidence research/design_knowledge
```

With the pinned assets and matrices available, add `python -m research.decision_evidence.lab.acceptance --hybrid`. The scripted tests launch real MCP clients and server processes in fresh homes with a minimal environment. They do not measure an unconstrained coding agent's tool choice or compare live design assistants.
