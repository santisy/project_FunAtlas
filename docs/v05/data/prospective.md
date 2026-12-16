# An actor check removed too many useful accounts

**The procedure missed all three preregistered targets.** From 1,800
unseen priority passages it produced 72 passing records. Two isolated AI
readers agreed on the support and design value of 64 (88.9%). Including
the labels and optional fields they endorsed 52 (72.2%). None of these
trial sources can enter the proposed data edition.

| Decision measure | Target | Observed | Descriptive 95% interval |
| --- | ---: | ---: | ---: |
| Graded passes | At least 80 | 72 | — |
| Both readers endorse support and usefulness | 90% | 64/72 | 79.6–94.3% |
| Both also endorse every supplied field | 85% | 52/72 | 61.0–81.2% |

The Wilson intervals treat rows as independent Bernoulli observations.
Shared titles, the sampling mix and related AI readers limit that
interpretation. These figures measure the review experiment. They cannot
establish real play behavior or designer success.

## Where did the material go?

The [fixed sample](../../../research/data_recovery/audits/prospective-input.json)
covers 1,509 titles. Every source pool contributed 70 English and 30
Simplified Chinese passages per discovery group. This selection targeted
the priority portion of an early slice of each queue. It oversamples some
groups, and the recovery set had already attracted attention in an older
study. No estimate here applies to the entire Steam archive.

| Pool | Passages | Drafts with anchors | Detail checks | Final Flash checks | Passed |
| --- | ---: | ---: | ---: | ---: | ---: |
| Ranked first draw | 600 | 421 | 365 | 138 | 31 |
| Remaining unused material | 600 | 200 | 147 | 53 | 12 |
| Earlier unresolved records | 600 | 462 | 391 | 135 | 29 |
| Total | 1,800 | 1,083 | 903 | 326 | 72 |

The [checks](../../../research/data_recovery/verified_account.py)
required two literal fragments in the source. In 178 cases the draft
suggested a personal action with no first-person marker. Two had an
unexpected shape. The independent score for the actor was the first low
score for 404 drafts. Flash raised 113 more actor objections in its
reasoning check. A source can describe a perfectly useful mechanic
without saying the writer tried it. Penalizing a mistaken personal label
does not recover that description.

## What do the withheld examples show?

The readers inspected every pass and 40 of 1,011 withheld drafts, mixed
in one packet. Of 72 passes, both endorsed 66 for support, 70 for design
value and 59 for fields considered separately. Four lacked support in
both readings. Of 40 sampled holds, both endorsed 29 statements and 15
complete records. The other 971 withheld drafts are ungraded. Reasons
for disagreement remain private along with the original passages.

The [earlier check](claim-short.md) had returned 30 supported statements
from 30 survivors on previously examined data. This fresh sample shows
why the exploratory result was insufficient. The next test asks another
model to classify a clause without seeing its proposed labels.

## Reproduce the evaluation

The [protocol](../../../research/data_recovery/prospective-plan.md),
[draw](../../../research/data_recovery/audits/prospective.json),
[anonymous ratings](../../../research/data_recovery/audits/prospective-ratings.tsv)
and [count tables](../../../research/data_recovery/audits/prospective-results.json)
record the decision. With the private archives, both sets of provider
receipts and the rating files, run the following command from the
repository root. It regenerates both model paths offline, checks source
and request digests and verifies the masked draw and public tables.

```sh
.venv/bin/python -m research.data_recovery.audit_table
```
