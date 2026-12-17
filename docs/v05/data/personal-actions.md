# Finding player actions in first-person reviews

**Two AI readers fully endorsed 171 of 459 model approvals**
from 21,070 first-person review passages (0.81% of passages).
Both readers found 306 supported and useful. Of those, 135
still lacked agreement on the fields. Even an accurate account of progress
can leave the player's decision unclear. These are **candidates** for a
[separate check of gameplay responses](response-review.md).

![Model checks and paired AI endorsements of first-person gameplay accounts](personal-actions.svg)

The [first batch of existing notes](interaction-index.md) yielded 491 game
effects and 54 evaluations. None of those 545 links captured an action the
player took. This study asked directly about actions in a separate set
of previously unassigned review passages.

## Which reviews entered the study?

We started with passages that Gemini Decision 2 marked `retain`.
The [registered plan](../../../research/data_recovery/personal-plan.md) excluded prior assignments,
controls and study material, including all 432 passages in the
[source diagnostic](player-actions.md). We selected every remaining
passage with a first-person expression.
A connective marks time, condition, reason or contrast. Games can recur
across ranges, so each game count applies only to its own row.

| Range | Retained pool | Selected | Games selected | English | Simplified Chinese | With connective | Without |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [coverage](../../../research/data_recovery/audits/personal-coverage-inputs.json) | 19,159 | 8,358 | 4,029 | 7,323 | 1,035 | 5,366 | 2,992 |
| [depth](../../../research/data_recovery/audits/personal-depth-inputs.json) | 33,149 | 12,712 | 3,495 | 10,963 | 1,749 | 7,304 | 5,408 |

The first range yielded [80](../../../research/data_recovery/audits/personal-coverage-audit.json) approvals with two full endorsements.
That met the threshold of 12 for reading further ranges. The threshold
only tests feasibility. The [earlier procedures](action-comparison.md)
remain unqualified for automatic acceptance.

## What did the model check?

DeepSeek Flash could propose at most one English account per passage.
Each draft needed separate excerpts for the situation and the action.
Flash then made 1,284 checks against the original passages
in new conversations. Each range row counts a passage once. Invalid drafts include
unfinished replies and failures of format, safety or source matching.
Invalid checks include unusable responses and malformed final records.
Unresolved calls can occur at either step. The two connective rows
regroup the same passages across ranges.

| Range or group | Passages | Skipped | Invalid draft | Invalid check | Unresolved | Vetoed | Approved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [coverage](../../../research/data_recovery/audits/personal-coverage-proposals.tsv) | 8,358 | 7,687 | 97 | 28 | 0 | 327 | 219 |
| [depth](../../../research/data_recovery/audits/personal-depth-proposals.tsv) | 12,712 | 11,893 | 108 | 37 | 1 | 433 | 240 |
| With connective | 12,670 | 11,591 | 154 | 46 | 1 | 554 | 324 |
| Without connective | 8,400 | 7,989 | 51 | 19 | 0 | 206 | 135 |
| All | 21,070 | 19,580 | 205 | 65 | 1 | 760 | 459 |

Vetoes count the first failed check in order. A proposal also needed
a matching topic after all six checks passed.

| Actor | Action | Situation | Link | Precision | Usefulness | No topic |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 21 | 415 | 174 | 20 | 20 | 57 | 53 |

## How often did the readers endorse an account?

Two AI readers independently graded each packet of up to 220 proposals
without seeing the verdicts. Packets mixed every approval with a sample
of up to one veto per four approvals. Under the [rubric](../../../research/data_recovery/rubrics/personal.md),
**core** requires both readers to endorse source support and design
usefulness. **Full** also requires both to endorse every field. A split
means just one reader gave full endorsement. Neither means both withheld it.

Graded shows the number reviewed out of all proposals with that verdict.
Percentages and descriptive 95% Wilson intervals use only graded cases.
A dash indicates an empty denominator.

| Range or group | Verdict | Graded | Core | Full | 95% interval for full | Split | Neither |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [coverage](../../../research/data_recovery/audits/personal-coverage-votes.tsv) | Model approvals | 219/219 | 151 | 80 (36.5%) | 30.4%–43.1% | 23 | 116 |
| [coverage](../../../research/data_recovery/audits/personal-coverage-votes.tsv) | Held controls | 54/327 | 15 | 2 (3.7%) | 1.0%–12.5% | 2 | 50 |
| [depth](../../../research/data_recovery/audits/personal-depth-votes.tsv) | Model approvals | 240/240 | 155 | 91 (37.9%) | 32.0%–44.2% | 23 | 126 |
| [depth](../../../research/data_recovery/audits/personal-depth-votes.tsv) | Held controls | 60/433 | 22 | 3 (5.0%) | 1.7%–13.7% | 2 | 55 |
| With connective | Model approvals | 324/324 | 212 | 110 (34.0%) | 29.0%–39.3% | 37 | 177 |
| With connective | Held controls | 79/554 | 20 | 3 (3.8%) | 1.3%–10.6% | 3 | 73 |
| Without connective | Model approvals | 135/135 | 94 | 61 (45.2%) | 37.0%–53.6% | 9 | 65 |
| Without connective | Held controls | 35/206 | 17 | 2 (5.7%) | 1.6%–18.6% | 1 | 32 |
| All | Model approvals | 459/459 | 306 | 171 (37.3%) | 33.0%–41.8% | 46 | 242 |
| All | Held controls | 114/760 | 37 | 5 (4.4%) | 1.9%–9.9% | 4 | 105 |

The audit withheld 288 model approvals. All vetoes
stayed out, including 5 fully endorsed controls. The controls
cannot measure missed actions among skipped passages. Readers can share
errors. The counts describe judgments on self-reports. They cannot establish
how often players take an action, why they chose it or what caused it.
Publication requires separate source and uniqueness checks.

## What did the additional readings cost?

Receipt summaries put the estimated Flash charges plus reserves at
**26.35194288 CNY**. The totals include unfinished replies and
any reserves for unresolved calls. They exclude collection, the original
Gemini screen and the separate AI readers.

| Range | Draft calls | Check calls | All calls | Unfinished | Unresolved | Estimated CNY | Reserved CNY |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [coverage](../../../research/data_recovery/audits/personal-coverage-summary.json) | 8,358 | 574 | 8,932 | 26 | 0 | 11.05413564 | 0.00000000 |
| [depth](../../../research/data_recovery/audits/personal-depth-summary.json) | 12,712 | 710 | 13,422 | 44 | 1 | 15.26470124 | 0.03310600 |
| All | 21,070 | 1,284 | 22,354 | 70 | 1 | 26.31883688 | 0.03310600 |

Run `python -m research.data_recovery.personal_report coverage depth --check`
from the checkout to verify the public summaries, replay the masked votes
and compare this page and its figure offline. Use `--write` to regenerate
both files. Raw reviews and individual provider receipts remain private.
