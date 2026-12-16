# Finding player actions in first-person reviews

**Two AI readers fully endorsed 80 of 219 model approvals**
from 8,358 first-person review passages (0.96% of passages).
Both readers found 151 supported and useful. Of those, 71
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

The first range yielded [80](../../../research/data_recovery/audits/personal-coverage-audit.json) approvals with two full endorsements.
That met the threshold of 12 for reading further ranges. The threshold
only tests feasibility. The [earlier procedures](action-comparison.md)
remain unqualified for automatic acceptance.

## What did the model check?

DeepSeek Flash could propose at most one English account per passage.
Each draft needed separate excerpts for the situation and the action.
Flash then made 574 checks against the original passages
in new conversations. Each range row counts a passage once. Invalid drafts include
unfinished replies and failures of format, safety or source matching.
Invalid checks include unusable responses and malformed final records.
Unresolved calls can occur at either step. The two connective rows
regroup the same passages across ranges.

| Range or group | Passages | Skipped | Invalid draft | Invalid check | Unresolved | Vetoed | Approved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [coverage](../../../research/data_recovery/audits/personal-coverage-proposals.tsv) | 8,358 | 7,687 | 97 | 28 | 0 | 327 | 219 |
| With connective | 5,366 | 4,855 | 76 | 21 | 0 | 252 | 162 |
| Without connective | 2,992 | 2,832 | 21 | 7 | 0 | 75 | 57 |

Vetoes count the first failed check in order. A proposal also needed
a matching topic after all six checks passed.

| Actor | Action | Situation | Link | Precision | Usefulness | No topic |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 9 | 166 | 84 | 9 | 9 | 26 | 24 |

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
| With connective | Model approvals | 162/162 | 108 | 57 (35.2%) | 28.3%–42.8% | 17 | 88 |
| With connective | Held controls | 43/252 | 9 | 1 (2.3%) | 0.4%–12.1% | 1 | 41 |
| Without connective | Model approvals | 57/57 | 43 | 23 (40.4%) | 28.6%–53.3% | 6 | 28 |
| Without connective | Held controls | 11/75 | 6 | 1 (9.1%) | 1.6%–37.7% | 1 | 9 |

The audit withheld 139 model approvals. All vetoes
stayed out, including 2 fully endorsed controls. The controls
cannot measure missed actions among skipped passages. Readers can share
errors. The counts describe judgments on self-reports. They cannot establish
how often players take an action, why they chose it or what caused it.
Publication requires separate source and uniqueness checks.

## What did the additional readings cost?

Receipt summaries put the estimated Flash charges plus reserves at
**11.05413564 CNY**. The totals include unfinished replies and
any reserves for unresolved calls. They exclude collection, the original
Gemini screen and the separate AI readers.

| Range | Draft calls | Check calls | All calls | Unfinished | Unresolved | Estimated CNY | Reserved CNY |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [coverage](../../../research/data_recovery/audits/personal-coverage-summary.json) | 8,358 | 574 | 8,932 | 26 | 0 | 11.05413564 | 0.00000000 |

Run `python -m research.data_recovery.personal_report coverage --check`
from the checkout to verify the public summaries, replay the masked votes
and compare this page and its figure offline. Use `--write` to regenerate
both files. Raw reviews and individual provider receipts remain private.
