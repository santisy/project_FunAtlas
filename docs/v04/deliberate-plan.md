# An exploratory repeat with a different first-turn writer

The [earlier prospective comparison](../../eval/v04/first-turn/results.md) found that an additional reviewer approved every draft. This study tests a single alternative writer on those **same 24 maker requests**. The defects and the aggregate outcome of that comparison were known before this plan. This repeat is exploratory. It cannot establish performance on new cases or justify deployment without a separate validation.

## Fixed before the new calls

The [registration](../../scripts/studio/deliberate/protocol.py) verifies the first study's locked prompts, assignment, retrieval registration, evidence pack and original calls. It replays the planner and writer locally with their recorded outputs. No new serving requests, game searches, source selections or planner completions are permitted. Neither project data nor real designer conversations enter these fixtures.

Each of the 24 synthetic briefs has a numeric or qualitative decision with either a single or compound restriction. Every game group contributes all four combinations. The two input variants for each case are exactly the earlier writer's serialized user messages. One includes the same complete offered records in the same order. The other changes only the evidence list to empty. The original answer and review never enter the new request. Before contacting the provider, hash all 48 serialized inputs and both possible requests for each. Check the length of the retry with the complete original message. Do not shorten an evidence window or change a maker's wording.

The operator seals this plan, one candidate, the generation and scoring scripts, the request hashes and an independently seeded order before the first paid call. The fresh 256-bit seed determines a new generation sequence, the two source conditions' order and the masked allocation. Two cases per game group start with records and two without. Use all 24 permutations of four panel positions exactly once and independently shuffle the panel labels. The archived original drafts were written during the earlier experiment. Their generation time and order cannot be randomized anew.

## One candidate, no second model judgment

The [isolated writer](../../src/funatlas/studio/deliberate.py) uses the same DeepSeek Flash deployment. It enables thinking with high effort, a total generation limit of 4,096 tokens and no temperature parameter. The prompt asks for a concrete legal change, a checkable feasibility statement, two explanations of a voluntary choice, different predictions on a common variable measure, a reversal result and a boundary on transferring an outside observation. It has no worked case or predetermined outcome. It retains the original answer fields, source policies, key binding and transfer-question checks. It does not include the earlier automatic review.

This intervention bundles different instructions, provider mode, output budget and decoding settings. The contrast estimates this combined change on reused tasks. It cannot isolate thinking or any one sentence of the prompt.

Each of the 48 new requests may use the same single schema and citation-format retry as the original parser, with a fixed suffix and the same user message. Never retry for weak content, an invalid design, a non-proposal or truncation. Record failed attempts. A terminal validation failure, truncation, insufficient answer or clarification contributes no proposal and fails all four axes. Retain the provider's public output, token usage, timing, finish status and request digest. Discard private provider reasoning. The shared meter stores usage metadata only. In addition to that guard, the new study reserves at most CNY 4 at the conservative peak estimate, equivalent to CNY 2 at the off-peak estimate. Stop on an uncertain charge and reconcile before continuing. Report incomplete collection if it cannot be resolved.

## Masked comparisons

Each panel shows the same maker request and previously fixed case criterion, followed by four anonymous answers. Two are the original first drafts with records and without. The other two are new drafts under the corresponding condition. Only the proposal text, mechanism, predictions and experiment are visible. Suppress the reference block and serving metadata. Use the [same scoring guide](../../scripts/studio/first_turn/protocol.py) as before. A null answer is a failure. Exact duplicates in a panel receive identical boolean vectors.

Two independent assistant reviewers each rate all 96 slots before seeing the new assignment. The first review is primary. The second assesses robustness. Require a short public note and four booleans for each answer. Both reviews assess compliance with maker limits, one concrete alteration, distinguishable explanations of the same decision and a variable common measure with a reversal result. All four must pass. Seal both file hashes before unmasking. Score the earlier replies afresh within the new panels. Familiar examples and recognizable wording can weaken masking.

The primary contrast is the count of gains, losses, joint passes and joint failures for the candidate versus the archived original within each evidence condition. The secondary contrast measures supplying records within each writer. Report per-axis counts, overall and per-axis agreement, proposals and unavailable outputs, citations, attempts, cached and generated tokens, estimated cost and median summed provider latency including the shared recorded planner. Report new charges separately from archived use. Keep disagreements and all failures. Draw no conclusions about player enjoyment or which specific record caused a change.

## Reproduce the study

The [report](../../eval/v04/deliberate/report.json) and both sets of transcripts can be checked offline from the repository root. These commands need neither an API key nor a database. Hashes check consistency of the published files. They cannot authenticate unsigned model responses.

```sh
uv run --frozen python -m scripts.studio.deliberate.run check
uv run --frozen pytest -q scripts/studio/deliberate/test_study.py
```

For a **paid** repetition with the same archived baseline and a new assignment, supply the API key in the environment and use a fresh private folder. Only the command with the live flag can send a request.

```sh
set -e
work=$(mktemp -d)/trial
uv run --frozen python -m scripts.studio.deliberate.run seal --root "$work"
uv run --frozen python -m scripts.studio.deliberate.run write --root "$work" --live
uv run --frozen python -m scripts.studio.deliberate.run proof --root "$work"
```

Give reviewers only the two files in `$work/masked` and the printed canonical panel digest. This digest is SHA-256 over compact UTF-8 JSON with sorted keys. Save the two independently sealed files unchanged as `$work/review-a.json` and `$work/review-b.json`. Check their individual byte hashes, then score and replay.

```sh
uv run --frozen python -m scripts.studio.deliberate.run score --root "$work"
uv run --frozen python -m scripts.studio.deliberate.run check --root "$work"
```
