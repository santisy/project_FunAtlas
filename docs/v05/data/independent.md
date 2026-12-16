# Checking a clause without suggesting the index labels

We drew 1,800 previously unseen priority passages from 1,480 games. The
[plan](../../../research/data_recovery/independent-plan.md) prespecified
two quality targets. **Both were missed.** Neither these passages nor
the earlier trial enter a new edition.

| Measure on passing proposals | Target | Result | Descriptive 95% interval |
| --- | ---: | ---: | ---: |
| Graded by both readers | 80 or more | 160 of 172 | — |
| Both endorse source support and design usefulness | 90% | 139/160 (86.9%) | 80.8–91.3% |
| Both also endorse every field | 85% | 134/160 (83.8%) | 77.3–88.7% |

A new writer used a fixed reporting phrase and prepared a short clause
and two private source anchors. A Decision classifier saw the original
passage and statement without the proposed labels. The writer abstained
on 443 reviews. Copy, format, safety and anchor checks removed 286 more.
Of the remaining 1,071 proposals, the classifier held 615 over the topic,
166 over the reporting type, 25 over scope and 61 over usefulness. These
counts show the first objection in a fixed order. A separate Flash check
accepted 172 of the 204 that remained.

| Input pool | Drawn | Proposed | Passed | Sampled passes | Joint core | Joint all |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Ranked | 600 | 404 | 75 | 68 | 60 | 59 |
| Unselected | 600 | 268 | 35 | 34 | 26 | 23 |
| Earlier label disagreements | 600 | 399 | 62 | 58 | 53 | 52 |

Both isolated AI readers saw a shuffled packet which also included 40
held proposals. They agreed on support and utility for 35 of those 40,
and on every field for 21. This makes a blanket rejection of disputed
sources wasteful. Passing mistakes included turning a design objective
into a requirement, deleting the condition for a reward and inferring
a causal relationship from concurrent events. Several broad complaints
failed to identify the information or action a designer could change.

The reader files were sealed after both readers finished. The intervals
use a Wilson score for one binary outcome per record. Related AI readers
and repeated games limit the independence assumption. These labels cannot
establish player behavior, truth about a game or success of a redesign.

## Follow-up on the same proposals

A subsequent [Flash reading](../../../research/data_recovery/reread.py)
tested for unsupported qualifications and independently assigned the type
and at most two topics. It saw no writer labels. Restricting the 160
graded passes to the 130 it accepted retained 117 core endorsements and
114 full endorsements. In the separate [cost control](matched-cost.md),
it accepted 124 of 237, of which 106 had core and 103 full endorsements.
One of the 397 replies was truncated. The new filter by itself would lose
usable records and has inconsistent precision. These are exploratory
results on previous drawings. They cannot qualify the revised procedure.

The [ratings](../../../research/data_recovery/audits/independent-ratings.tsv)
and [aggregate report](../../../research/data_recovery/audits/independent-results.json)
include the masked sample of held cases. To reproduce the private checks
offline with the operator archive, run the following commands.

```sh
.venv/bin/python -m research.data_recovery.independent audit
.venv/bin/python -m research.data_recovery.reread_trial
```
