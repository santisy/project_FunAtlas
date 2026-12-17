# How player evidence changes an agent's design advice

**17 December 2026 · v0.5 · 804 requests across six game groups**

Two AI reviewers preferred the evidence-assisted edit over an unaided edit on 87 of 300 design tasks. They preferred the unaided edit on 39. The more complex approach did not beat the simpler two-pass search. **Keep the default unchanged.** These judgments concern proposed edits. Only playtesting can tell us how a game feels to players.

[Two-page report](engine-decision.pdf) · [Protocol](../../eval/v05/engine-decision/protocol.md) · [Votes and replay](../../eval/v05/engine-decision/) · [Study log](../../research/maker_workflows/technical_record/log.md) · [Earlier engine comparisons](engine-selection.md)

## What an agent can do

Consider a maker asking when to offer a hint in a puzzle. [Four player accounts](data/response-review.md) describe consulting a guide, asking a friend, stopping for the day and quitting. These are different outcomes. A designer can measure all four without assuming a hint would have prevented any of them.

| Step | What the agent does | What stays verifiable |
| --- | --- | --- |
| Search | Call `locate_player_reports`, or browse 24 or 96 candidates with `browse_player_reports` and pick up to eight with `select_player_reports`. | `inspect_evidence` returns the original published statement, source, digest and limitations. |
| Challenge | Use `challenge_design` to look for a competing interpretation. Record corrections with `revise_design_notes`. | Project notes belong to this session. They cannot rewrite the shared corpus. |
| Check the rules | Use `inspect_choice_space`, `compare_decision_paths` or `inspect_tradeoffs` on a supplied model of the game. | Results depend on the supplied states, actions and constraints. |
| Plan a test | Ask `choose_design_probe` which observation could change the decision. | The tool only plans the check. A [browser playtest and replay](../v04/timing.md) are separate evidence. |

## Run the optional investigation server

Use the [local PostgreSQL setup](../../README.md#connect-a-local-agent) and a full checkout. The first install downloads the pinned search encoder. If already cached, omit `--fetch`. Build the two files once at new paths. The announcement index is optional.

```sh
export FUNATLAS_EDITION=v05
uv run --frozen funatlas --v05 install --fetch
uv run --offline --frozen python -m funatlas.studio.statement_index .cache/v05/players
uv run --offline --frozen python -m funatlas.studio.case_index .cache/v05/changes
uv run --offline --frozen python -m funatlas.studio.investigation_mcp \
  --index .cache/v05/players --scoped --announcements .cache/v05/changes
```

Use the last command as the client's stdio process. Call `dataset_status` first. Then try `locate_player_reports` with these arguments.

```json
{
  "request": {
    "query": "When a puzzle felt impossible, did someone seek help or stop for the day?",
    "genre": "puzzle",
    "titles": "genre_only"
  }
}
```

The server runs locally unless the operator enables `--live`, which adds a metered DeepSeek Flash reader. With announcements enabled, `find_change_examples` pairs a dated change and a report from the same game. Check that the mechanic matches. Timing alone cannot establish a patch effect.

The optional `--scoped` path narrows the contextual vector search in memory and rescores in PostgreSQL. In [two timing runs](../../research/maker_workflows/technical_record/log.md), all 1,776 measured cycles matched the reference results and selected provenance. Median browse, select and inspect time fell by 28.6–35.9%. These measurements exclude startup and answer generation. A separate filter audit completed only one of its two planned runs.

## What was measured

The frozen [edition](overview.md) contains 20,114 records, including 16,570 player statements across 4,584 games. The [12 additional audited accounts](../../eval/v05/reviews/personal-depth/observations.jsonl) were outside this index.

Twenty-five fresh AI author contexts wrote 600 requests without seeing the library. Each contributed four questions in each of six genres. There were 150 personal accounts, 150 comparisons, 150 new edits and 150 revisions. Another 144 prompts targeted known pairs of reports and 60 asked for conclusions the evidence could not support. Those controls have separate denominators.

The 4,320 method assignments yielded 3,947 distinct responses after identical evidence sets were shared within a question. Two masked evidence reviews covered each response. Two separate practical reviewers compared edits without citations or method labels. All reviewers were AI contexts in the same model family. An unaided writer could see that it had no reports.

| Method | Complete / 300 open | At least partial / 300 open | Both targets in eight / 144 controls |
| --- | ---: | ---: | ---: |
| H · Literal hybrid search | 1 | 134 | 73 |
| A · Two passes with fixed alternate queries | 5 | 167 | 91 |
| B · Follow up on missing conditions | 7 | 171 | 90 |
| C · Add a source-linked handbook | 8 | 175 | 87 |
| D · Add opinions about specific aspects | 7 | 181 | 86 |

Hybrid retrieval combines lexical and vector results. A–D read up to 12 reports twice and select at most eight in total. Only published statements reach the writer. The handbook guides selection. U is an unaided writer used only for design. The single secondary comparison surviving correction was A over H on known pairs, a gain of 18/144. No method earned complete credit on 292 open questions. That leaves the cause unresolved. It does not establish that the library lacks the evidence.

## Decision

| Primary comparison | Wins | Losses | Unresolved | Net points and 95% interval | Adjusted p |
| --- | ---: | ---: | ---: | ---: | ---: |
| D vs U, practical preference | 87 | 39 | 174 | +16.0 [9.0, 23.3] | 0.0000685 |
| D vs A, practical preference | 37 | 51 | 212 | −4.7 [−11.3, 2.0] | 0.331 |
| D vs A, complete open answers | 2 | 0 | 298 | +0.7 [0.0, 1.7] | 0.500 |

Net points equal 100 times wins minus losses divided by 300. The first row includes 69 shared ties and 105 disagreements. Intervals resample the 25 authors. Each primary comparison required a gain of at least ten points, a positive lower bound and a Holm-adjusted paired sign test below 0.05. One of three passed. All three safety checks passed. All six approaches received 300/300 feasibility votes, so that measure failed to distinguish them.

## Verify offline

The [evaluated source revision](https://github.com/santisy/project_FunAtlas/tree/7f4db82ec09443967847a0eb7e4ee7dcf9f4b99f) precedes the optional MCP integration. Run from the repository root with Python 3.10 or newer.

```sh
cd eval/v05/engine-decision
sha256sum -c SHA256SUMS
python3 -I -S verify.py
```

The replay reconstructs all 29 comparisons from anonymized votes. It cannot validate the original judgments or reproduce model sampling. Raw reviews, hidden prompts and private provider receipts stay outside the export.
