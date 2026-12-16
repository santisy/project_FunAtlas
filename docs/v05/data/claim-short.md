# Did shorter claims preserve the evidence?

**Both blind readers endorsed 58 of 70 short statements for support and
usefulness (82.9%). They endorsed every supplied field on 39 of those
statements (55.7% of passes).** They also endorsed 12 complete cards among
30 sampled holds.

These are exploratory results. The study revisited the same 1,080 passages
as the [single-topic trial](claim-confirmation.md). One experiment drafted
new statements for priority passages. A separate experiment rechecked the
120 earlier passes with their original wording and reader grades. Only
35 passages yielded a pass in both writing trials.

## What changed with the shorter format?

The [short writer](../../../research/data_recovery/atomic.py) aimed for one
interaction and a linked detail. It attempted the 605 passages with a
usefulness score of at least 0.5. The other 475 had no short draft. The
writer used a different sentence opening for a rule, personal experience,
opinion or wish. It supplied one topic and two source phrases.

Some drafts used the rule opening while labeling the sentence an opinion
or feature. The [mode repair](../../../research/data_recovery/relations.py)
reconsidered only drafts stopped by format or schema validation. It
changed those conflicting labels to rule before either source check. The
sentence stayed fixed. A matching opening alone could never establish
support.

| Proposed cards | Proposals | Reached final review | Passed | Both endorsed statement | Both endorsed whole card |
| --- | ---: | ---: | ---: | ---: | ---: |
| Unchanged | 257 | 202 | 65 | 53 | 36 |
| Opinion relabeled as rule | 230 | 50 | 5 | 5 | 3 |
| Feature relabeled as rule | 35 | 4 | 0 | 0 | 0 |
| With repair, total | 522 | 256 | 70 | 58 | 39 |

The same 65 passes survived unchanged. Of the five additions, the readers
split on one field set and both rejected one. The repair required 265
additional score checks and 54 more final reviews for three additional
joint endorsements of complete cards.

After repair, 83 attempts still lacked a valid proposal, including 39
format failures. The [score checks](../../../research/data_recovery/short_trial.py)
held 266 proposals. Reporting mode was the first low score for 128 and
actor for 77. The final review held 186 more, including 84 actor objections,
27 added details, 27 topic objections and eight incomplete reviews.
No passing card retained a condition or response.

## How did the blind readers vote?

The [sealed packet](../../../research/data_recovery/audits/short.json)
mixed all 70 final cards with 30 of 452 held proposals selected by a
fixed hash. Two AI readers independently compared each card to its
passage without seeing the decisions. They graded support for every
assertion, usefulness to a designer and accuracy of all supplied fields
separately. Optional omissions carried no penalty. Combined votes require
the same reader to endorse each component.

| Sample | Test | Both yes | A only | B only | Neither | Agreement |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Passed, 70 | Support | 66 | 1 | 0 | 3 | 98.6% |
| | Usefulness | 62 | 1 | 2 | 5 | 95.7% |
| | Fields | 44 | 1 | 2 | 23 | 95.7% |
| | Support and usefulness | 58 | 2 | 2 | 8 | 94.3% |
| | All three | 39 | 2 | 3 | 26 | 92.9% |
| Held, 30 | Support | 22 | 0 | 1 | 7 | 96.7% |
| | Usefulness | 26 | 0 | 1 | 3 | 96.7% |
| | Fields | 17 | 0 | 2 | 11 | 93.3% |
| | Support and usefulness | 19 | 0 | 1 | 10 | 96.7% |
| | All three | 12 | 0 | 1 | 17 | 96.7% |

Shortening can drop the reference point of a comparison. Indexing also
remained difficult. Among the 58 jointly endorsed statements, both readers
rejected the fields for 16 and split on three. Seven of those 16 cards
carried the loss topic. A completed action alone need not imply failure,
reset or progression. A single field vote cannot identify every defect.

The remaining 422 held proposals have no reader grades. Neither the
pass count nor the small sample of holds establishes how many useful
claims the workflow missed.

## What if we only rechecked the earlier 120 cards?

The quick and reasoning checks each reviewed the same 120 earlier passes.
They saw the passage, statement, mechanic, reporting mode and topic.
The last row also required [four separate scores](../../../research/data_recovery/detail_check.py)
of at least 0.80 each for actor, logic, strength and details. This cutoff
was explored on the same data. Counts below use the earlier blind grades.

| Extra check | Kept | Both rejected support | Both endorsed statement | Both endorsed whole card | Neither endorsed whole card |
| --- | ---: | ---: | ---: | ---: | ---: |
| None | 120 | 16 | 95 | 83 | 26 |
| Quick | 117 | 16 | 93 | 81 | 26 |
| Reasoning | 38 | 2 | 35 | 28 | 7 |
| Reasoning and four scores | 30 | 0 | 29 | 23 | 5 |

Quick retained all 16 jointly unsupported claims. Reasoning withheld 14
of those, along with 55 of the 83 jointly endorsed cards. Four reasoning
reviews ended early, including three on jointly endorsed cards. The last
filter kept 30 statements with unanimous support but lost 60 of the 83
complete endorsements. The readers could share errors. There was no human
adjudication or fresh test of these choices.

## Verify offline

The [aggregate results](../../../research/data_recovery/audits/short-results.json)
include verdict counts, paired comparisons and reader agreement. The
first command tests public totals and synthetic cases. The second runs
the [offline verifier](../../../research/data_recovery/short_report.py)
with private records. It checks the seals, joins both audits, reconstructs
request hashes and mode changes, and compares the aggregate byte for byte.
It uses saved decisions without reopening provider ledgers.

```sh
.venv/bin/python -B -m pytest -q tests/studio/test_short_report.py
.venv/bin/python -B -m research.data_recovery.short_report
```
