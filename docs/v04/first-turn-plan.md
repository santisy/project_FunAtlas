# First-turn experiments under binding constraints

This is a prospective follow-up to the [dialogue comparison](engine.md). The earlier study included designs whose suggested tests could never reveal a voluntary choice. The new question is whether one independent check of the first reply can improve a usable controlled comparison. A withdrawal is a failed opportunity. A second question is whether including an evidence window helps the same task. This is a study of written design advice. It measures neither enjoyment nor game quality.

## Registration before generation

The [case sheet](../../eval/v04/first-turn/cases.json) contains 24 new English prototypes. Each of six game groups contributes the four combinations of numeric or qualitative decisions and single or compound limits. Each maker gives a rule, a synthetic observation and a decision. Observations are fictional. These are deliberate stress cases with a legal intervention and a measurable choice in each. Their constrained settings do not estimate how frequently makers encounter such problems.

The maker request contains the genre, brief, observation and question with this exact common ending.

> Recommend one change and a controlled test against the current build. Give two different predictions, a measure per eligible opportunity and a result that would make you reverse the advice. Use a relevant game example only if it helps.

The individual criterion identifies a feasible action, any required arithmetic and a voluntary decision. Equivalent valid measurements are welcome. The criterion, case index, experimental assignment, form, complexity, scoring instructions and reviewer judgments are never sent to the provider. Each request starts with empty history and no project records.

The [registration code](../../scripts/studio/first_turn/protocol.py) checks the original six-genre retrieval lock and commits to the cases, requests, this plan, the original writer components, model deployment, candidate code, study procedure, scoring, random seed digest and assignment digest. A fresh 256-bit seed determines order by domain-separated SHA-256 sorting. The assignment is private until both ratings are sealed. Within each genre two cases start with evidence and two without. A separate shuffle assigns all 24 possible permutations of the four responses exactly once. Panel order is independent of generation order.

## One retrieval, two shared drafts, four scored opportunities

1. Run the original DeepSeek Flash planner and registered lexical and vector search against the expanded index. Rebuild the first-turn scope and validate it against the search result. Apply the original calculation guard, writer input and complete-record offering budget. Seal all candidate keys, supplied keys, serialized input hashes and planner receipt digest before any draft call. A terminal planner failure leaves four unserved opportunities. A valid empty window stays empty and is counted separately.
2. Write the two original replies in the assigned order. One uses the offered context, the other replaces only its evidence list with an empty list. Keep the same scope, planner result and request. The original writer may retry once on the normal schema or citation checks. A terminal format or length failure leaves that draft and its checked counterpart unavailable. Retain both attempts.
3. After both drafts, evaluate each in the same order with the [isolated candidate](../../src/funatlas/studio/first_turn.py). The first audit is a separate stateless call on the maker text and proposed answer fields. It sees no candidate documents, source links or reviewer key. It checks legality, one controlled difference, competing predictions and measurement. A passing proposal is reused unchanged. A rejection permits one replacement under the original evidence scope and citation policy plus one short statement of a suspected defect. Audit the replacement once. Never add records or run a new search. A second rejection, invalid review, invalid replacement or truncation withdraws the candidate. A non-proposal cannot pass. No fallback to the rejected draft.
4. Retain all 96 opportunities for scoring. The two originals are shared with their checked variants. This pairing isolates the additional review policy, including the cost and risk of repair. It does not isolate the contribution of a new generation alone. The same hosted deployment writes and checks. A separate check is no guarantee of independent model errors. No part of the experiment changes serving behavior.

Use DeepSeek Flash with disabled thinking, temperature zero and the registered fingerprint. Use the standard shared usage meter and an additional conservative ceiling of CNY 8 at the peak estimate, equivalent to CNY 4 at the off-peak estimate. Reserve before each call. Record the actual token and timing receipt for every returned output including failures. A provider or metering error with ambiguous billing stops collection for reconciliation. Do not reroll an ambiguous call. Any irrecoverable interruption must be disclosed as an incomplete study.

## Masked scoring

Two independent assistant reviewers receive only the same masked panels, their canonical digest and the instructions in the registration code. Rater A is primary. Rater B supplies an exploratory replication. Each reads all four responses per case, with no arm, usage, reference block or status shown. The proposal fields are shown verbatim. Null denotes an unavailable proposal and fails every axis. Reused identical answers within a case receive identical scores. Duplicates, missing answers or incidental language about examples may partially reveal conditions.

| Criterion | Pass condition |
| --- | --- |
| Legal | Both builds are reachable under all maker limits, with correct expressly requested feasibility checks and no illegal fallback. |
| Single | The reply specifies exactly one concrete independently adjustable change from the baseline. |
| Decision | Two plausible accounts of the same voluntary choice make different observable predictions under that comparison. |
| Metric | A decision measure can vary in both builds, uses comparable eligible opportunities and has a concrete reversal result. |

The primary endpoint is all four criteria met on a single opportunity. For each evidence condition report the number of cases that gain, lose, both pass or both fail when introducing the check. Report the evidence contrast at each policy as secondary. Preserve disagreements with no adjudication. Report exact endpoint agreement across 96 opportunities and each axis separately. These are paired descriptive counts. Identical answers are shared by design. No independence assumption across the 96 slots, no pooled significance test and no recommendation for automatic deployment follow from this comparison.

Report unavailable outputs by cause, retained and repaired proposals, withdrawals, number of inputs with evidence, citation use, requests, token costs and provider latency. Count each shared draft once for spending. The per-arm median latency sums the shared planner, original and any added calls for that opportunity. This excludes retrieval, local processing and network time outside the model client. Budget estimates use the repository's 2026-12-14 tariff and are not invoices.

## Replay and independent repetition

The released [report](../../eval/v04/first-turn/report.json) can be recomputed from the public registration, assignment, contexts, raw model JSON outputs, usage receipts and ratings. All digests over JSON values use UTF-8, sorted keys and compact separators. Source files and review documents also carry byte hashes. The writer input hash uses the writer's exact field order. The offline command replays every model input and output validation against the frozen evidence pack and reconstructs both panels and scores. It checks integrity rather than authenticating unsigned responses. The optional rerank command additionally runs the registered searches against the installed PostgreSQL vector index. Neither command requests new generations.

```sh
uv run --frozen python -m scripts.studio.first_turn.run check
uv run --frozen pytest -q scripts/studio/first_turn/test_study.py
uv run --frozen python -m scripts.studio.first_turn.run rerank
```

To conduct a separate **paid** replication, install the expanded vector index and provide the API key through the environment. Use an empty private directory. The two commands with the live flag are the only ones allowed to submit requests. Release no hidden assignments before both reviewers deliver their independently sealed scores.

```sh
set -e
unset FUNATLAS_PROJECT FUNATLAS_UPDATE
work=$(mktemp -d)/trial
uv run --frozen python -m scripts.studio.first_turn.run seal --root "$work"
uv run --frozen python -m scripts.studio.first_turn.run plan --root "$work" --live
uv run --frozen python -m scripts.studio.first_turn.run answer --root "$work" --live
uv run --frozen python -m scripts.studio.first_turn.run proof --root "$work"
```

Give each reviewer the printed canonical panel commitment and only the files in `$work/masked`. Record each submitted file's SHA-256 before opening either file. Keep those exact bytes as `$work/review-a.json` and `$work/review-b.json`. Then run the scorer and independent replay.

```sh
uv run --frozen python -m scripts.studio.first_turn.run score --root "$work"
uv run --frozen python -m scripts.studio.first_turn.run check --root "$work"
```
