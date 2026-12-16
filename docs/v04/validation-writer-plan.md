# Independent validation of the two first-turn writers

This study evaluates the two existing first-turn writers on fresh, independently authored synthetic requests. The [exploratory repeat](deliberate-plan.md) reused cases whose earlier failures were known. A separate assistant supplied the [new case sheet](../../eval/v04/validation-writer/cases.json) without access to those scenarios or results. It was sealed at 22:58 UTC on December 15, 2026, before the exploratory panels were opened.

The original and candidate writers were both frozen before this sheet was prepared. The evaluation runner was developed using the schema, aggregate lengths and genre counts. No case text, solutions or ratings were used to tune the writers. This validation is a small stress test. It cannot establish population rates or measure player enjoyment.

## Commitments

The case file SHA-256 is `e97dceb7947972ef8bb1011cc0165abc0895019b57ea9a23ea506a9a55a23e32`. It contains two cases in each of six game groups. The [registration script](../../scripts/studio/validation_writer/protocol.py) reads only the sealed bytes and verifies the first study's retrieval and writer registration, the previously frozen candidate code, this plan, the scoring procedure, all new requests and an independently seeded allocation before starting paid work.

- Submit exactly the genre, brief, question and observation. Preserve the author's complete question. No added suffix. The case ID and criterion are for verification and scoring only.
- Start a clean history for each maker. Keep updates and private project observations disabled. Use the original expanded PostgreSQL vector edition and DeepSeek Flash deployment. The original planner, retrieval, source filtering, scope, calculation check and offering budget run once per case.
- Record all candidate and offered keys. Construct and commit the initial and retry request digests for all four conditions before starting any writer call. The evidence condition changes only the evidence list. The two writers see identical serialized user messages under the same condition. A valid empty window remains empty. No window is reselected after seeing a reply.
- Generate all four replies anew. Use the original writer with thinking disabled and a 1,700-token limit. Use the existing [candidate](../../src/funatlas/studio/deliberate.py) with thinking enabled at high effort and a 4,096-token limit. Keep each writer's instructions, decoding and output schema unchanged. There is no automatic reviewer or new prompt candidate. The comparison measures the combined change in instructions, decoding and output budget.
- Draw a private 256-bit seed. Randomize case order and the order of generated conditions within cases. Randomize panel order and answer positions independently. For both four-condition schedules, randomly choose the odd or even permutations and shuffle the resulting 12 unique orders over the cases. Each arm occupies each position three times. Each ordered adjacent pair occurs three times. Reveal the assignment only after sealing both reviews.

## Failures and cost

The original planner and each writer permit one existing schema or citation-format retry. Record every returned attempt, including failures. A truncation is terminal. Do not retry because a suggestion is undesirable. A missing plan makes all four opportunities unavailable. A missing draft, failed validation, truncation, clarification or other non-proposal receives no credit. Retain all 48 opportunities in the denominators and distinguish their causes. Never substitute a different writer.

Use the joint usage meter and a separate CNY 4 peak estimate ceiling, equivalent to CNY 2 off peak under the repository tariff. Check the reservation before each paid call. Stop and reconcile an uncertain charge. If recovery is impossible, mark the study incomplete. Never reroll a missing request. Keep public message content and usage only. Exclude private provider reasoning. Report every planner and writer attempt, all unavailable slots, number of replies with valid citation keys, timing and incremental estimated charges. Sum the planner and writer provider durations for each case and condition when reporting medians. This excludes retrieval and local processing. Count each actual planner call once in the cost total.

As a separate descriptive check, inspect every returned public answer for a named reference title, an explicit outside attribution or a distinctive external example. Check any such mention against the offered records and the maker's own wording. Record these separately from the citation keys and transfer questions. A common game term alone does not establish source use. The check cannot detect unacknowledged influence or establish that a source caused a suggestion. It does not change the masked scores.

## Assessment

Two independent assistant reviewers receive only the maker facts, author criterion, masked answers, canonical panel commitment and [common directions](../../scripts/studio/first_turn/protocol.py). Omit the reference blocks, usage, status, model settings and method labels. Repeated identical answers within one panel receive the same verdict. Missing proposals appear as null and fail all four axes. Null slots or a distinctive style may weaken masking.

Each reviewer assigns four booleans and one brief public note. A complete pass requires a legal proposal under all stated constraints, exactly one concrete change, distinguishable rival predictions about the same decision and a variable common measurement with a result that reverses the advice. Seal the two individual review byte hashes before unmasking. The first review is primary and the second checks robustness. Preserve disagreements without adjudication.

The primary paired comparison counts gains, losses, joint passes and joint failures for the candidate against the original writer, separately with and without offered records. Secondary comparisons measure the effect of supplying records within each writer. Report all four criterion totals, complete passes and exact agreement by axis and endpoint. A design experiment can pass these criteria while being ineffective in an actual implementation. Reference quality and actual player reactions require separate evaluation.

## Replay

From the repository root, replay the [registered output](../../eval/v04/validation-writer/report.json) and test the procedure without network or credentials. The optional last command also redoes the searches against the original installed PostgreSQL vector index. Cached outputs make these checks deterministic. Hashes detect changed records but do not authenticate unsigned completions.

```sh
uv run --frozen python -m scripts.studio.validation_writer.run check
uv run --frozen pytest -q scripts/studio/validation_writer/test_study.py
uv run --frozen python -m scripts.studio.validation_writer.run rerank
```

For a separate **paid** repetition, use a private directory, the installed expanded index and the API key in the environment. Only the two commands with the live flag can submit requests. A repeated run on these public cases is no longer a fresh holdout.

```sh
set -e
unset FUNATLAS_PROJECT FUNATLAS_UPDATE
work=$(mktemp -d)/trial
uv run --frozen python -m scripts.studio.validation_writer.run seal --root "$work"
uv run --frozen python -m scripts.studio.validation_writer.run plan --root "$work" --live
uv run --frozen python -m scripts.studio.validation_writer.run write --root "$work" --live
uv run --frozen python -m scripts.studio.validation_writer.run proof --root "$work"
```

Share only the files in `$work/masked` and the printed canonical SHA-256 with the two reviewers. The canonical hash uses compact UTF-8 JSON with sorted keys. Confirm both independently submitted byte hashes and store the exact files as `$work/review-a.json` and `$work/review-b.json`. Score and verify from the same private directory.

```sh
uv run --frozen python -m scripts.studio.validation_writer.run score --root "$work"
uv run --frozen python -m scripts.studio.validation_writer.run check --root "$work"
```
