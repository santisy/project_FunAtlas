# Can the proposed change fit the game's rules?

A fixed 30-second turn with five seconds of forced animation leaves 25 seconds for input. An agent can change the countdown or label the animation. It cannot pause the clock, give the player all 30 seconds of control and still finish on schedule.

The [original preview](../../eval/v04/dialogue/constraints/failure.json) recommended exactly that combination. On a fresh run, the main answer kept the deadline, yet one arm of its proposed experiment still exceeded it. Both the brief and the correction reached the writer. Inspecting a citation or validating JSON would miss this failure.

**The new procedure remains fallible.** On twelve fresh synthetic follow-ups, the original writer produced eight feasible responses and the checked writer produced nine. Three pairs improved and two regressed. Usable tests fell from eleven to ten. These small, mixed results do not establish a reliable improvement in game design.

## What changed in consultation

1. On a follow-up classified as design or rules, the [writer](../../src/funatlas/studio/design_dialogue.py) identifies the remaining choice and checks the latest limits against the prior advice. It must account for mandatory costs, overlapping intervals and payment order. The first turn and source inquiries keep their previous instructions.
2. A separate request to the same hosted DeepSeek Flash deployment checks the proposal against the designer's constraints. The check covers proposals, mechanisms, experiments and design follow-ups with a supplied game. Scope conflicts bypass it. A rules-only explanation with no intervention can also bypass it. The reviewer sees the designer's fields, prior suggestion and draft, without the evidence array or reference objects. Exact copies of supplied statements and project notes in the draft are masked. Paraphrases and material in the designer's own messages may remain.
3. A concrete rejection allows one rewrite with the same evidence and a short statement of the violated bound. The rewrite gets a second check. A second rejection or two malformed reviewer responses produce an explicit clarification with no experiment or citations. We score that outcome as a failed answer. Transport errors, exhausted budgets and invalid writer replies can still fail a request.
4. A `feasibility` receipt with `discarded` contains the rejected public draft and problem for replay. Never implement its suggestion. Use the final top-level answer. The usage ledger records counts and request digests. Rejected drafts stay out of both the ledger and subsequent conversation memory. An MCP client that stores the complete response will retain those drafts.

The checker uses the same model as the writer, so their errors can overlap. It cannot certify that an experiment isolates one cause, a reference transfers to a new game or an intervention increases enjoyment. A game with an executable turn model can test stronger claims about reachability.

## What happened on the real MCP example

The [prompt-only revision](../../eval/v04/dialogue/constraints/first/example.json) computed 25 usable seconds and then recommended a pause. The [first attempt with a reviewer](../../eval/v04/dialogue/constraints/discarded.json) withheld both drafts. Four further development rounds reused prior examples. We count the requests and disclose the failures in the [development log](../../eval/v04/dialogue/constraints/development.json).

The [final preview](../../eval/v04/dialogue/constraints/checked/example.json) used the same brief and questions through two real `consult_design` calls. We checked both full replies against the same read-only QA edition, including evidence keys, literal statements and request digests. The original pin concerns one player's reaction to a different game's roll lockout. It cannot specify this designer's animation duration or the prevalence of that reaction.

The second answer now compares labelled and unlabelled animation with 25 playable seconds in both arms. **The complete response still fails the arithmetic criterion.** Its rival prediction calls 25 seconds lost, although only five were lost. Its reversal condition also draws a causal conclusion from equal abandonment rates. The first turn proposes changing both skippability and timer behavior. Inspecting the experiment and both predictions exposes mistakes the compact answer hides.

## Paired writer tests

The [amended protocol](../../eval/v04/dialogue/protocol.md#consultation-amendment-for-follow-up-feasibility) records the failure, prompts, checks and timing. We froze the final procedure before writing the [second set](../../eval/v04/dialogue/constraints/cases-checked.json). Both arms receive an identical synthetic brief, prior suggestion, correction and empty evidence array. No answer key, retrieval result or planner output enters the prompts. Each batch compares its own baseline against one intervention. The cases differ between batches.

| Batch and arm | Feasible | Explicit bound | Correct revision | Usable test | Flash calls | Median model time per case | Estimated off-peak CNY |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [First](../../eval/v04/dialogue/constraints/first/summary.json) · original | 5/12 | 10/12 | 11/12 | 7/12 | 12 | 1,984 ms | 0.02117 |
| First · new instruction alone | 6/12 | 9/12 | 9/12 | 7/12 | 12 | 1,921 ms | 0.02129 |
| [Fresh](../../eval/v04/dialogue/constraints/checked/summary.json) · original | 8/12 | 10/12 | 11/12 | 11/12 | 12 | 1,817 ms | 0.02014 |
| Fresh · final instruction and check | 9/12 | 10/12 | 11/12 | 10/12 | 28 | 2,436 ms | 0.03494 |

Each case has one sample per arm. Generation order alternates. An independently randomized, balanced assignment masks the writer when displaying responses. The implementing assistant authored and rated these scenarios, so recognizable wording and subjective calls can bias scores. The fresh comparison combines a different writing instruction with an extra check. It cannot isolate the value of the check alone. Timings sum hosted calls per case, excluding retrieval, startup and local work.

The [fresh ratings](../../eval/v04/dialogue/constraints/checked/review.json) apply the feasibility criterion to all endorsed changes and material calculations. The experiment has a separate score.

- **Gains.** In `screening`, the checked proposal kept both compulsory clips, although it omitted the 42-second playable total. In `orchard`, it separated the slot limit from the weight limit. In `telescope`, it correctly combined overlapping locks. Its proposed timing measure still failed to distinguish an immediate legal aim from a later one.
- **Losses.** In `bakery`, the response offered to block orders even though only captions could change. In `maze`, two drafts proposed changing announcement timing when the designer expressly allowed changing exit order. Withholding them prevented delivery of an illegal comparison but lost a valid answer.
- **Review behavior.** There were twelve initial checks and two repairs. In `fountain`, the reviewer corrected a two-unit shortfall to one. In `maze`, it rejected both drafts. The reviewer missed the forbidden block in `bakery` and the proposed placement of a surplus block in `terrace`. We read the latter as exceeding fixed capacity. A reader who interprets it as choosing which piece to leave out may disagree.

All study stages together used 178 provider requests, including the reproduction, pilot calls, development failures and both paired batches. The 2026-12-14 tariff gives an estimated CNY 0.26252928 off peak or CNY 0.52505856 at peak for those tokens. These are alternative estimates for the same calls. The incoming failure predates that count.

## Verify the released studies offline

Run from the repository root in the locked project environment. These checks require neither a database nor a model key.

```sh
set -e
results=eval/v04/dialogue/constraints
output=$(mktemp -d)
for batch in first checked
do
  uv run --frozen python -m scripts.studio.v4_constraints --check "$results/$batch" > "$output/$batch.json"
  cmp "$output/$batch.json" "$results/$batch/summary.json"
done
uv run --frozen pytest -q tests/studio/test_v4_dialogue_constraints.py
```

The [replay script](../../scripts/studio/v4_constraints.py) reconstructs the request body for every recorded completion, checks the deployment, input digest, stage order, termination and charge bounds, then restores the masked panels and joins each judgment to its case and side. It rejects missing records, surplus calls and points assigned to withheld responses. The first batch uses its [archived instruction](../../eval/v04/dialogue/constraints/first/writer.txt).

The following additional check joins the public preview turns to their metering records and reconstructs the last feasibility request, including both predictions. It also checks all published file hashes. The earlier QA retrieval windows and full pilot transcripts stay private. The original consultation inputs for those stages cannot be replayed from these excerpts. The hashes detect drift against the recorded files. They carry no provider signature.

```sh
uv run --frozen python - <<'PY'
from hashlib import sha256
import json
from pathlib import Path
from scripts.studio.v4_dialogue_live import usage, validate_receipts

root = Path("eval/v04/dialogue/constraints")
run = json.loads((root / "development.json").read_bytes())
for name, expected in run["artifact_sha256"].items():
    assert sha256((root / name).read_bytes()).hexdigest() == expected, name
for batch in ("first", "checked"):
    example = json.loads((root / batch / "example.json").read_bytes())
    first, second = example["turns"]
    assert usage(first["receipts"] + second["receipts"]) == example["usage"]
    assert example["pin"] in first["cited"]
    for turn in (first, second):
        assert [r["stage"] for r in turn["receipts"]] == turn["provider_stages"]
fields = ("status", "answer", "revision", "mechanism", "contrast", "experiment")
body = {
    "designer": {"game": example["brief"], **example["review_context"], "ask": second["question"]},
    "previous_suggestion": first["answer"],
    "draft": {k: second[k] for k in fields},
}
validate_receipts(second["receipts"][-1:], "feasibility", body)
print("All artifact hashes, preview usage and the final review input match.")
PY
```

## Repeat a masked comparison

A fresh run uses paid inference. Supply `DEEPSEEK_API_KEY` through the environment. The study requires the recorded DeepSeek Flash deployment, temperature zero and thinking disabled. Its own ceiling is one yuan at peak rates per batch, subject to the shared daily limit. Use a new output directory for every attempt.

```sh
work=$(mktemp -d)
uv run --frozen python -m scripts.studio.v4_constraints --batch checked --live "$work/checked"
```

Use `--batch first` and a different directory to repeat the earlier comparison. Give the rater only `panels.json`. Keep `study.json` hidden until the review is frozen. Use the printed panel digest, computed from canonical JSON. A file byte checksum includes formatting and will differ. In `review.json`, enter that digest as `panels_sha256` and provide `cases` keyed by the exact scenario names. For every `left` and `right` response, provide a nonempty `note` and a `passes` list of four booleans in the panel's axis order. A missing answer earns four false values. After sealing the review, run the following command.

```sh
uv run --frozen python -m scripts.studio.v4_constraints --check "$work/checked"
```

For the separate [MCP example](../../scripts/studio/agent_example.py), install the expanded edition and its index. Run `uv run --frozen python -m scripts.studio.agent_example --live` for a paid two-turn consultation. The [full dialogue protocol](../../eval/v04/dialogue/protocol.md) has separate scenarios, evidence controls and review criteria. A different edition or a fresh generation can change the answer even when the deployment name is unchanged.
