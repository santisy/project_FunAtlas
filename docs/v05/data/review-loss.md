# Why does the median game have one Steam review note?

Across **7,300 games**, the medians were **32 captured reviews, 6 sampled and 1 retained**. The light plan capped 5,656 games at six passages each. A selected passage still had to support a specific claim about play. Each retained review contributes one note, an English paraphrase linked to its source.

![Of 545,678 review texts, 432,527 were outside all draws. The original study published 13,023. Two updates added 737. With 88 earlier notes, the total reached 13,848.](review-loss.svg)

For **Hexcells (Steam 265890)**, 133 of 200 captured reviews supplied a candidate passage. The light plan sampled 6 and all 6 passed the source check. A separate model reading disagreed on 3 topic labels, failed to locate a supporting phrase once and skipped one passage. One note remained. [Trace those decisions](../../v04/collection.md#how-many-passages-survived-review) or look up another game in the [per-game TSV](review-loss.tsv).

## Where did sampling stop?

Steam returned 597,497 English and Simplified Chinese review rows for the [December 15, 2026 cutoff](../../v04/collection.md#selection-before-model-calls). Input checks excluded 984 rows. Repeated IDs or identical text accounted for 50,835 more. The remaining 545,678 documents count distinct texts within each game. Authors can appear more than once. Announcements and discussions are excluded throughout the review counts.

| Original selection | Documents | What happened |
| --- | ---: | --- |
| Already cited | 88 | Earlier notes carried forward outside all three draws. |
| No candidate passage | 145,422 | No window survived the original length, formatting, safety and reuse rules. |
| Candidate outside the study draw | 294,482 | Ranking, score thresholds and quotas limited selection. |
| Sampled in the study | 105,686 | One passage per review, including the deckbuilder supplement. |

The [sampling plans](../../../eval/v04/field/sampling.jsonl) record 400,168 review windows before per-game selection, at most one per document. They give counts per game but cannot isolate how many the cap alone excluded. Two updates drew previously unsampled reviews from the same pages. The three runs retained 13,760 of 113,151 sampled reviews (12.2%). The 432,527 reviews outside all draws include the 88 earlier records.

Of 531,830 captured reviews without a retained note, **432,439 (81.3%) never entered a draw**. Another 92,663 were screened out of the study and 6,728 were screened out of the updates.

The [private passage index](../passage-depth.md#where-do-the-sets-overlap) uses different rules. It excludes edited reviews and allows multiple windows per document. Its usable count cannot serve as an intermediate step in this study.

## How much did the plan matter?

The first three rows group games by sampling plan. The next six regroup the same games by discovery cohort. **Study** and **Updates** count draws. **Kept** and **Added** count the respective publications. **Final** includes earlier notes.

| Plan or cohort | Games | Captured | With window | Study | Kept | Updates | Added | Earlier | Final |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Light plan | 5,656 | 327,330 | 226,467 | 27,885 | 4,566 | 0 | 0 | 0 | 4,566 |
| Depth plan | 400 | 110,308 | 85,371 | 11,999 | 1,737 | 7,465 | 737 | 0 | 2,474 |
| Original plan | 1,244 | 108,040 | 88,330 | 65,802 | 6,720 | 0 | 0 | 88 | 6,808 |
| Deckbuilder | 1,244 | 108,040 | 88,330 | 65,802 | 6,720 | 0 | 0 | 88 | 6,808 |
| Puzzle | 1,244 | 127,878 | 91,274 | 9,401 | 1,656 | 1,057 | 97 | 0 | 1,753 |
| Management | 1,244 | 96,838 | 71,713 | 7,667 | 1,236 | 2,048 | 197 | 0 | 1,433 |
| Idle | 1,244 | 106,375 | 73,716 | 9,084 | 1,412 | 1,445 | 149 | 0 | 1,561 |
| Arcade | 1,244 | 68,614 | 46,785 | 7,984 | 1,221 | 1,665 | 187 | 0 | 1,408 |
| Tabletop | 1,080 | 37,933 | 28,350 | 5,748 | 778 | 1,250 | 107 | 0 | 885 |
| All games | 7,300 | 545,678 | 400,168 | 105,686 | 13,023 | 7,465 | 737 | 88 | 13,848 |

* The **light** [selector](../../../scripts/studio/field/selection.py) interleaved language and recommendation groups, required a lexical score of at least two and took up to six passages. 4,041 games filled all six slots. No game in this plan could reach ten retained reviews.
* Each additional cohort contributed 80 games to the **depth** plan. The original limit was 26 ranked passages plus six selected by hash. Only 133 of these games received later draws.
* The **original** deckbuilder plan allowed nine passages per vote-filtered language and recommendation group and four per recent group. It drew 15,657 reviews and kept 1,914. The supplement took 50,145 remaining passages scoring at least two and kept 4,806.

These plans allocated different budgets, so comparisons between cohorts also reflect sampling choices. The first two numeric columns below give per-game medians. The percentiles and maximum count retained reviews. Percentiles include games with zero reviews and use linear interpolation between ordered values.

| Plan | Captured | Sampled | P25 | Median | P75 | P90 | P95 | Max | Games with zero retained |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Light | 31.5 | 6 | 0 | 1 | 1 | 2 | 3 | 5 | 2,685 |
| Depth | 279 | 32 | 3 | 5 | 10 | 12 | 13 | 17 | 18 |
| Original | 19 | 12 | 0 | 1 | 6 | 18 | 28 | 63 | 515 |
| All games | 32 | 6 | 0 | 1 | 2 | 4 | 9 | 63 | 3,218 |

Of the **3,218 games with zero retained**, 236 had no captured review, 71 had text but no candidate window, 130 had candidates but no draw and 2,781 had draws but no publication. The mean was 1.90 retained reviews per game. Only 338 games reached ten. The separate [coverage target](../../v04/depth-round.md) also requires three topics.

## Which checks kept a passage out?

Each original passage has one [final outcome](../../../eval/v04/field/decisions.tsv). The share uses all 105,686 study draws. A decision concerns the proposed observation from one passage. A different passage from that review could support another observation.

| Final outcome | Reviews | Share |
| --- | ---: | ---: |
| Filtered at extraction | 35,774 | 33.8% |
| Alignment failed | 3,408 | 3.2% |
| Source check failed | 22,829 | 21.6% |
| Topic or fields unresolved | 17,195 | 16.3% |
| Admission failed | 7,156 | 6.8% |
| Precision check failed | 6,114 | 5.8% |
| Other exclusions | 187 | 0.2% |
| Published | 13,023 | 12.3% |

* At **extraction**, the ledger marked 24,070 rows skipped, 5,307 weak and 2,863 with duplicate model response IDs. The **alignment** check flagged 2,181 cases where a wish, prediction or suggestion became evidence of play.
* Of 22,829 observations challenged at the **source check**, 9,644 had a topic objection, 2,626 a condition problem and 2,446 a certainty problem. Only 2,310 carried the literal `unsupported` verdict at this check.
* Two **admission checks** covered factual support, scope, usefulness and labels. The individual [precision check](../../v04/precision-audits.md) flagged 4,482 cases for label problems and returned 465 incomplete verdicts among its exclusions.
* **Other exclusions** include 46 prior holds, 3 sensitive cases, 43 repeated passages, 1 repeated claim, 46 editorial holds, 12 calibration exclusions and 36 validation exclusions.

### What did “unresolved fields” mean?

The [second reading](../../../eval/v04/field/refinement.jsonl) assigned topics from the source passage alone. Among the 17,195 unresolved observations, **14,057 (81.8%) lacked the proposed primary topic** in that reading. The reader skipped 1,147 passages, supplied no valid supporting phrase in 1,007 and returned 47 invalid labels. The field check found 519 missing feature phrases, 78 invalid responses and one vague case. Another 339 passed both status checks but had conflicting appraisals. The [projection rule](../../../scripts/studio/field/refine.py) implies opposite positive and negative labels for these cases. The rejected claims are private.

The [cumulative audit](../../../eval/v04/field/audit.json) answers a different question. 69,912 proposals yielded 66,504 aligned claims, 43,668 supported claims and 26,799 eligible field results. The drop of 16,869 includes 13 cases already marked held. It excludes the 339 conflicts above. Hence **16,869 − 13 + 339 = 17,195**. Another 7 held cases failed the source check. Adding stage differences to final exclusions would double-count passages.

Of the 26,799 eligible field results, 26,387 entered admission and 19,185 reached individual precision checks. Those checks passed 13,071 observations. The calibration and validation reviews withheld 48, leaving **13,023 published notes**.

## What did the later draws buy?

The [first update](../../v04/backfill.md) took 40 new passages per selected game, counting shared games once. The [second](../../v04/depth-round.md) allowed up to 80 depending on the coverage gap and remaining supply. Both excluded edited reviews and previous attempts. The loss columns count passages that stopped before or at the individual model check. The update ledgers give no finer breakdown of the 5,897 passages that stopped earlier. A coding assistant reviewed the surviving proposals and recorded holds.

| Update | Games | Draws | Lost before check | Lost at check | Proposed | Held | Added | Est. CNY |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| First | 72 | 2,880 | 2,255 | 204 | 421 | 122 | 299 | 9.06 |
| Second | 93 | 4,585 | 3,642 | 303 | 640 | 202 | 438 | 13.12 |
| Both | 133 | 7,465 | 5,897 | 507 | 1,061 | 324 | 737 | 22.18 |

The [original field pipeline](../../v04/costs.md#what-a-reader-can-verify) cost an estimated **CNY 367.43** across 162,060 recorded requests, including CNY 204.63 for source support and CNY 70.48 for precision. It also covered announcements, discussions and links. The two updates were separate review-only runs. They added 737 notes on 133 games that already had evidence. Estimates use recorded token usage and the historical tariff. These figures do not establish a review-only price for the original study, a future acceptance rate or the yield of relaxing any check.

## Reproduce the counts

Run `python -m scripts.studio.field.review_loss` from the repository root to check all four files offline. Add `--write` to regenerate them. The [script](../../../scripts/studio/field/review_loss.py) checks the original audit, [first](../../../eval/v04/backfill/summary.json) and [second](../../../eval/v04/depth-round/summary.json) updates, and [per-game intersections](../passage-depth.tsv). Verifying full document hashes against captured text requires the private archive.

The [TSV](review-loss.tsv) joins to the [title lookup](../../v04/reviews.csv) on `app`. The `window` column counts original candidates and `outside_study` counts those without an original draw. The `study_*` columns count cumulative stages, including the deckbuilder supplement. The admission and precision stages count entries into each check. The `outcome_*` columns partition study draws. The `unresolved_*` columns partition just the unresolved outcomes. The `first_*` and `second_*` columns describe the updates. The [JSON](review-loss.json) groups the same counts by cohort and plan, including distributions, detailed reason codes, paired admission verdicts (`direct4/fields4`) and cost estimates.
