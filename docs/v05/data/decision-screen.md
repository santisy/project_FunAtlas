# Which reviews warrant a closer reading?

On an independent sample of **1,080 passages**, the revised Google Decision 2
screen deferred 84. A blinded AI reader marked 79 of those noise and five
uncertain. All **653** passages that readers marked useful stayed in the
queue. This result measures a scheduling choice. A positive score cannot
establish a game rule, a player's motives or the cause of enjoyment.

## What the comparison measures

Each item is a single safe passage from a different Steam review in the
15 December 2026 capture. Each cohort supplied 60 English and 30 Simplified
Chinese passages from the [ranked draw](coverage-draw.md), plus the same
numbers from the [previously unselected pool](coverage-extension.md).
These balanced groups deliberately give scarce sources more weight than
live traffic. Differences between the two pools include how each chose its
passages. The results cannot estimate the fraction of the entire Steam archive
that is useful.

Three isolated AI readers split the packets. Each item got one judgment,
made without game identity metadata, ranking, source group, system scores or
the other readers' judgments. These are diagnostic labels, with no human
adjudication. News, discussions and wiki pages need their own tests.

| Policy applied to the same 1,080 items | Deferred | Useful missed | Uncertain deferred | Noise deferred |
| --- | ---: | ---: | ---: | ---: |
| Keep every eligible passage | 0 | 0 | 0 | 0 |
| Continue with ranked sources alone | 540 | 236 | 156 | 148 |
| Require a positive lexical signal | 488 | 194 | 148 | 146 |
| First Decision 2 policy | 2 | 0 | 0 | 2 |
| Revised Decision 2 policy | 84 | 0 | 5 | 79 |

The revised policy deferred 7.78% before low-score auditing, with 94.05%
noise among deferrals. It identified only 79 of 198 noise items. The upper
one-sided 95% binomial bound on the useful miss rate is 0.46%, assuming
independent trials with a common probability. Shared games and reader
bias can violate this assumption. The upper bound for Chinese passages
alone is 1.20%. Production keeps a deterministic 10% sample of low scores for
review. The paired experiment sends all eligible examples to Flash, including
predicted deferrals. Workload reduction and money saved are separate measures.

**Prioritization is another benefit.** The 605 items scoring at least 0.5
for usefulness contained 546 useful, 54 uncertain and five noise labels.
Processing that group first would find 83.61% of the useful items in 56.02%
of the queue. Stopping there would strand another 107 useful items.

| Slice | Passages | Useful | Deferred | Of those, noise | Missed useful |
| --- | ---: | ---: | ---: | ---: | ---: |
| Ranked | 540 | 417 | 21 | 20 | 0 |
| Outside the ranked draw | 540 | 236 | 63 | 59 | 0 |
| English | 720 | 405 | 65 | 61 | 0 |
| Simplified Chinese | 360 | 248 | 19 | 18 | 0 |
| Arcade | 180 | 106 | 20 | 19 | 0 |
| Deckbuilder | 180 | 77 | 20 | 19 | 0 |
| Idle | 180 | 128 | 10 | 9 | 0 |
| Management | 180 | 116 | 17 | 16 | 0 |
| Puzzle | 180 | 105 | 6 | 6 | 0 |
| Tabletop | 180 | 121 | 11 | 10 | 0 |

## Selection and replication

The [initial study](../../../research/data_recovery/decision-plan.md) used
720 other passages. The conservative rule deferred seven. After seeing
those results we tried several thresholds. The chosen cutoff deferred 59,
all labeled noise in development. We recorded the
[replication plan](../../../research/data_recovery/confirm-plan.md) before
drawing the second sample and retained the same question. The two effects
are reported separately to expose the role of threshold selection.

Each [request](../../../scripts/studio/field/decision_screen.py) uses one
passage and a three-way choice over useful, uncertain and noise. No batch
combines games in one context. The revised rule requires a noise score of at
least 0.55 and a usefulness score of at most 0.06. Missing scores and safety
blocks enter a separate hold. Deferrals are reversible and never erase a
source. A source can still contain a more useful passage elsewhere.

| Evaluation | Passages | Input tokens, including the question | Standard global cost at list price |
| --- | ---: | ---: | ---: |
| Development | 720 | 136,937 | USD 0.0136937 |
| Confirmation | 1,080 | 205,062 | USD 0.0205062 |

These figures are standalone replay costs under the
[Google Cloud tariff](https://cloud.google.com/model-garden/pricing) on
16 December 2026. The local ledger reuses identical responses across jobs
and charges them once. A separate accounting of downstream work is needed
for a net cost comparison.

## Reproduce without credentials

The [public rows and hashes](../../../research/data_recovery/prefilter)
contain random-looking case IDs, groups, reader decisions, scores and token
counts. They exclude raw passages, account identifiers and reader comments.
These rows reproduce the screen metrics, not the private source review.

~~~sh
uv run --offline --frozen python -m research.data_recovery.screen_report study
uv run --offline --frozen python -m research.data_recovery.screen_report confirm
uv run --offline --frozen pytest -q tests/studio/test_decision_screening.py
~~~
