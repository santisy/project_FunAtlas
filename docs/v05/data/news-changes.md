# Historical gameplay changes from Steam announcements

The optional supplement adds **114 dated changes across 114 games** from 512 of 4,343 [archived leads](news-inventory.md). It gives 105 games their first change record. Coverage rises from 619 to 724 of 7,300 listed games, with 1,087 change records in the combined edition.

**26 additions predate the listed Steam release day.** The other 88 appeared on or after it and cover 88 games, including 80 with no previous change record. Dates identify when the developer published the announcement. A reported change can concern an earlier build. The `prior` field stays empty. An announcement cannot establish current behavior, player reaction or the effect of the change on play.

## From passage to publication

| Cohort | Passages | Proposals | Model approvals | Paired approvals | Published | Games | First change |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Pilot](../../../eval/v05/changes/pilot/manifest.json) | 512 | 333 | 142 | 116 | 114 | 114 | 105 |

The first 512 passages form the pilot and the remaining 3,831 form confirmation. The queue rotates through games and favors strong English cues, limiting comparisons between cohorts. First changes are relative to the preceding edition. Each game has one addition in this cohort.

Screening or context checks stopped 1 passage. Of 511 draft requests, 178 yielded no usable proposal. A separate model check withheld 191 proposals. These losses include 60 drafts and 113 reviews with schema errors. No replies were truncated and no requests remain unresolved. An incomplete reply supplies no grade.

Of the model approvals, 26 lacked unanimous reader endorsement. Final checks removed 2 for unclear subjects. Each published record retains a source link, a date, a passage hash and two anchor hashes. The edition preserves the original cutoff and leaves live update cursors unchanged.

## What the two readers endorsed

Two AI readers worked separately, without seeing the route or model verdict. The [registered rule](../../../research/data_recovery/news-plan.md) requires at least 80 graded model approvals in each original sample. Both readers must endorse source support and design usefulness on at least 90%, and those plus topic, phase and operator on at least 85%.

| Reading | Model decision | Supported | Supported and useful | Also correct fields | Meets rule |
| --- | --- | ---: | ---: | ---: | --- |
| Pilot | Approved | 131/142 (92.3%) | 126/142 (88.7%) | 116/142 (81.7%) | No |
| Pilot | Held | 28/32 (87.5%) | 27/32 (84.4%) | 19/32 (59.4%) | — |

The pilot missed both thresholds. Under the [individual review plan](../../../research/data_recovery/news-census-plan.md), every publication requires unanimous approval, regardless of the confirmation result. Additional readings cannot change either sample result. Held controls stay unpublished even when both readers endorse them. They reveal potential losses after drafting only. Selecting records by agreement prevents using that agreement as an independent accuracy estimate.

## What a priority cutoff would lose

Decision saw only the passage. A useful score of at least 0.50 gave priority. Both lower routes continued to extraction when the context was safe. Flash costs include all confirmed drafts and checks. Games can occur in several rows.

| Cohort | Route | Screened | Draft calls | Proposals | Approved | Both readers | Published | Games | Flash CNY |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Pilot | Prioritize | 404 | 404 | 265 | 116 | 106 | 105 | 105 | 2.14336528 |
| Pilot | Retain | 107 | 106 | 68 | 26 | 10 | 9 | 9 | 0.53477064 |
| Pilot | Defer | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0.00121848 |

Keeping only priority passages would drop **9/114 (7.9%)** of the published changes. The supplement would lose 9 games, including 9 with no earlier change record. The cutoff would omit 107 drafts and CNY 0.53598912 of measured Flash usage. All screens would still be needed. This comparison holds review decisions fixed. Rerunning could change cache hits and prices. Recall across all announcements remains unknown.

## Provider costs

| Cohort | Stage | Requests | Attempts | Currency | Confirmed | Reserved | Upper bound |
| --- | --- | ---: | ---: | --- | ---: | ---: | ---: |
| [Pilot](../../../research/data_recovery/costs/news-pilot.json) | `news-screen` | 512 | 512 | USD | 0.0100140 | 0.0000000 | 0.0100140 |
| [Pilot](../../../research/data_recovery/costs/news-pilot.json) | `news-change` | 511 | 511 | CNY | 0.58215160 | 0.00000000 | 0.58215160 |
| [Pilot](../../../research/data_recovery/costs/news-pilot.json) | `news-review` | 333 | 333 | CNY | 2.09720280 | 0.00000000 | 2.09720280 |

From screening through model review, confirmed usage cost **USD 0.0100140 and CNY 2.67935440** across all inputs, or USD 0.0000878 and CNY 0.02350311 per published change. No reservations remain.

The [ledger method](cohort-expenses.md) prices Google Decision input and DeepSeek Flash cached input, uncached input and output at the applicable request-start tariff. Failed HTTP attempts retain their reservations even after a retry. Estimates include unpublished cases and exclude the masked readers, capture, storage, labor, serving and separate format trials. Neither the final invoice nor the full cost of publication is known.

## Reproduce the report

From the repository root, replay the votes and publication checks, recount games and verify aggregate requests and token prices without private files or network access.

```sh
.venv/bin/python -B -m research.data_recovery.news_report --through pilot
.venv/bin/python -B -m pytest -q tests/studio/test_news_report.py
```

Verification of passages and individual receipts requires the local archive, frozen runs and ledgers. The offline cost replay refuses changed files. Add `--write` to seal a missing aggregate.

```sh
.venv/bin/python -B -m research.data_recovery.news_report --cost pilot
```
