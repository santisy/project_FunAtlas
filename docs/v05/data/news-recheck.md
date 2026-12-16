# A second reading of recovered announcements

The optional [supplement](../../../eval/v05/changes/recheck/manifest.json) adds **427 dated changes across 306 games** to the [confirmation edition](news-changes.md).
It gives 131 games their first change record. The combined edition has 2,346 changes across 1,263 games.

## Which claims qualified

In the original review, the model sometimes repeated a classification
label in a field that required a verdict. The [format study](format-recovery.md)
asked seven numbered questions about each unchanged proposal. It excluded
any proposal with an earlier reader judgment, a negative or uncertain answer,
or an unfinished request. Of the 621 new checklists, 76 failed at least
one criterion and 5 were incomplete.

All 621 passages came from the original 4,343 attempts. This publication
decision adds no new source captures, screens or provider charges.
The format study already accounts for the additional model calls.

| Cohort | Rechecked | Model approved | First pair | Second pair | All four readers | Published |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Development | 61 | 53 | 37 | 40 | 36 | 35 |
| Confirmation | 560 | 487 | 414 | 418 | 400 | 392 |
| Total | 621 | 540 | 451 | 458 | 436 | 427 |

Each pair counted a claim only when both readers endorsed its support,
design usefulness and every classification field. The second pair read all
540 model approvals, including 89 controls that lacked full agreement from
the first pair. The second pair endorsed 22 controls. All controls remain
withheld.

Of the 451 claims the first pair endorsed, 15 lacked full agreement on the
second reading. That left 436 eligible for publication checks. Those checks
excluded 9 claims with unclear subjects. The duplicate check found no repeated claims.

Two isolated AI readers per packet judged the unchanged passages and proposals
under the [original rubric](../../../research/data_recovery/rubrics/news.md).
Three packets of 180 mixed both cohorts and previous outcomes. Readers saw
no game metadata, headlines, routes or earlier judgments. Wording in the text
itself could still identify a game. Readers can share mistakes. These selected
cases cannot estimate accuracy or recall for other announcements.

## Date and source limits

Of the additions, 100 predate the listed Steam release day.
The date marks publication of a developer announcement. The reported change
could concern another build. Each record keeps its announcement link,
passage digest and the byte ranges and digests of two literal anchors.
The previous state stays empty. An announcement cannot establish current
behavior or how players responded. The original cutoff and all live update
cursors stay fixed.

The [registered plan](../../../research/data_recovery/news-recheck-plan.md),
[masked frame](../../../research/data_recovery/audits/news-recheck-frame.tsv),
[draw](../../../research/data_recovery/audits/news-recheck-draw.json),
[new votes](../../../research/data_recovery/audits/news-recheck-ratings.tsv) and
[paired results](../../../research/data_recovery/audits/news-recheck-results.json)
trace the decision for each input, including withheld cases.
The [published records](../../../eval/v05/changes/recheck/observations.jsonl)
bind each claim to the original and repaired provider results and both readings.
Public replay verifies these commitments. Checking literal source bytes and
provider responses also requires the original private archive and receipts.

Run the public check from the repository root without credentials or network access.

```sh
.venv/bin/python -B -m research.data_recovery.news_recheck --public
```
