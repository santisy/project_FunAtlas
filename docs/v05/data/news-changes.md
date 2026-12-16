# Historical gameplay changes from Steam announcements

The optional supplement adds **946 dated changes across 559 games** from all 4,343 [archived leads](news-inventory.md). It gives 513 games their first change record. Coverage rises from 619 to 1,132 of 7,300 listed games, with 1,919 change records in the combined edition.

**199 additions predate the listed Steam release day.** The other 747 appeared on or after it and cover 468 games, including 428 with no previous change record. Dates identify when the developer published the announcement. A reported change can concern an earlier build. The `prior` field stays empty. An announcement cannot establish current behavior, player reaction or the effect of the change on play.

## From passage to publication

| Cohort | Passages | Proposals | Model approvals | Paired approvals | Published | Games | First change |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Pilot](../../../eval/v05/changes/pilot/manifest.json) | 512 | 333 | 142 | 116 | 114 | 114 | 105 |
| [Confirmation](../../../eval/v05/changes/confirmation/manifest.json) | 3,831 | 2,695 | 1,067 | 857 | 832 | 503 | 408 |

The first 512 passages form the pilot and the remaining 3,831 form confirmation. The queue rotates through games and favors strong English cues, limiting comparisons between cohorts. First changes are relative to the preceding edition. Additions span multiple dates for 202 games.

Screening or context checks stopped 7 passages. Of 4,336 draft requests, 1,308 yielded no usable proposal. A separate model check withheld 1,819 proposals. These losses include 426 drafts and 1,060 reviews with schema errors. Truncated replies numbered 14, and unresolved requests affected 1 passages. An incomplete reply supplies no grade.

Of the model approvals, 236 lacked unanimous reader endorsement. Final checks removed 27 for unclear subjects. Each published record retains a source link, a date, a passage hash and two anchor hashes. The edition preserves the original cutoff and leaves live update cursors unchanged.

## What the two readers endorsed

Two AI readers worked separately, without seeing the route or model verdict. The [registered rule](../../../research/data_recovery/news-plan.md) requires at least 80 graded model approvals in each original sample. Both readers must endorse source support and design usefulness on at least 90%, and those plus topic, phase and operator on at least 85%.

| Reading | Model decision | Supported | Supported and useful | Also correct fields | Meets rule |
| --- | --- | ---: | ---: | ---: | --- |
| Pilot | Approved | 131/142 (92.3%) | 126/142 (88.7%) | 116/142 (81.7%) | No |
| Pilot | Held | 28/32 (87.5%) | 27/32 (84.4%) | 19/32 (59.4%) | — |
| Confirmation | Approved | 178/200 (89.0%) | 175/200 (87.5%) | 166/200 (83.0%) | No |
| Confirmation | Held | 37/40 (92.5%) | 35/40 (87.5%) | 21/40 (52.5%) | — |
| Additional | Approved | 814/867 (93.9%) | 783/867 (90.3%) | 691/867 (79.7%) | — |
| Additional | Held | 159/173 (91.9%) | 141/173 (81.5%) | 90/173 (52.0%) | — |

The pilot missed both thresholds. Under the [individual review plan](../../../research/data_recovery/news-census-plan.md), every publication requires unanimous approval, regardless of the confirmation result. Additional readings cannot change either sample result. Held controls stay unpublished even when both readers endorse them. They reveal potential losses after drafting only. Selecting records by agreement prevents using that agreement as an independent accuracy estimate.

## What a priority cutoff would lose

Decision saw only the passage. A useful score of at least 0.50 gave priority. Both lower routes continued to extraction when the context was safe. Flash costs include all confirmed drafts and checks. Games can occur in several rows.

| Cohort | Route | Screened | Draft calls | Proposals | Approved | Both readers | Published | Games | Flash CNY |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Pilot | Prioritize | 404 | 404 | 265 | 116 | 106 | 105 | 105 | 2.14336528 |
| Pilot | Retain | 107 | 106 | 68 | 26 | 10 | 9 | 9 | 0.53477064 |
| Pilot | Defer | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0.00121848 |
| Confirmation | Prioritize | 2,812 | 2,808 | 1,980 | 840 | 696 | 682 | 436 | 14.76284328 |
| Confirmation | Retain | 1,015 | 1,013 | 713 | 227 | 161 | 150 | 128 | 5.76862704 |
| Confirmation | Defer | 4 | 4 | 2 | 0 | 0 | 0 | 0 | 0.01732288 |

Keeping only priority passages would drop **159/946 (16.8%)** of the published changes. The supplement would lose 71 games, including 64 with no earlier change record. The cutoff would omit 1,124 drafts and CNY 6.32193904 of measured Flash usage. All screens would still be needed. This comparison holds review decisions fixed. Rerunning could change cache hits and prices. Recall across all announcements remains unknown.

## Provider costs

| Cohort | Stage | Requests | Attempts | Currency | Confirmed | Reserved | Upper bound |
| --- | --- | ---: | ---: | --- | ---: | ---: | ---: |
| [Pilot](../../../research/data_recovery/costs/news-pilot.json) | `news-screen` | 512 | 512 | USD | 0.0100140 | 0.0000000 | 0.0100140 |
| [Pilot](../../../research/data_recovery/costs/news-pilot.json) | `news-change` | 511 | 511 | CNY | 0.58215160 | 0.00000000 | 0.58215160 |
| [Pilot](../../../research/data_recovery/costs/news-pilot.json) | `news-review` | 333 | 333 | CNY | 2.09720280 | 0.00000000 | 2.09720280 |
| [Confirmation](../../../research/data_recovery/costs/news-confirmation.json) | `news-screen` | 3,831 | 3,831 | USD | 0.0727825 | 0.0000000 | 0.0727825 |
| [Confirmation](../../../research/data_recovery/costs/news-confirmation.json) | `news-change` | 3,825 | 3,825 | CNY | 3.89774008 | 0.00000000 | 3.89774008 |
| [Confirmation](../../../research/data_recovery/costs/news-confirmation.json) | `news-review` | 2,695 | 2,695 | CNY | 16.65105312 | 0.03789200 | 16.68894512 |

From screening through model review, confirmed usage cost **USD 0.0827965 and CNY 23.22814760** across all inputs, or USD 0.0000875 and CNY 0.02455407 per published change. With reserves, the upper bound is USD 0.0827965 and CNY 23.26603960.

The [ledger method](cohort-expenses.md) prices Google Decision input and DeepSeek Flash cached input, uncached input and output at the applicable request-start tariff. Failed HTTP attempts retain their reservations even after a retry. Estimates include unpublished cases and exclude the masked readers, capture, storage, labor, serving and separate format trials. Neither the final invoice nor the full cost of publication is known.

## Reproduce the report

From the repository root, replay the votes and publication checks, recount games and verify aggregate requests and token prices without private files or network access.

```sh
.venv/bin/python -B -m research.data_recovery.news_report --through confirmation
.venv/bin/python -B -m pytest -q tests/studio/test_news_report.py
```

Verification of passages and individual receipts requires the local archive, frozen runs and ledgers. The offline cost replay refuses changed files. Add `--write` to seal a missing aggregate.

```sh
.venv/bin/python -B -m research.data_recovery.news_report --cost pilot
.venv/bin/python -B -m research.data_recovery.news_report --cost confirmation
```
