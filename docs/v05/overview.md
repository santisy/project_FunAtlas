# What the optional v0.5 edition contains

**20,099 searchable records across 7,300 catalog games.** The [review edition](../../eval/v05/editions/coverage.json) and [change supplement](../../eval/v05/changes/recheck/manifest.json) add 2,502 Steam review notes and 1,373 historical changes to [v0.4 with both review updates](../v04/updates.md#use-the-two-historical-updates). The cutoff stays at 2026-12-15 UTC. The [install guide](snapshot.md) covers local use and verification.

[How we judge a review](data-methods.md) · [How to verify the counts](#verify-the-numbers)

![Steam review texts, indexed observations, coverage and distribution by game](review-coverage.svg)

## From collection to searchable records

![Processing and release counts for player reviews and developer announcements](publication.svg)

| Source | Collected | Previous index | Added | Current index |
| --- | ---: | ---: | ---: | ---: |
| [Steam reviews](data/capture-depth-method.md) | 545,678 texts | 13,848 | 2,502 | **16,350** |
| [Steam announcements](data/news-changes.md) | 100,022 items | 973 | 1,373 | **2,346** |
| [Public discussions](../v04/community.md) | 2,740 posts | 205 | 0 | 205 |
| [Wikipedia](../v04/wiki.md) | 266 articles | 481 | 0 | 481 |
| [Store descriptions](../v02/data.md) | Earlier study | 717 | 0 | 717 |
| **Total** | | **16,224** | **3,875** | **20,099** |

The [announcement recheck](data/news-recheck.md) recovered 427 of the 621 proposals with incomplete forms in the original draw. The chart includes 540 additional model approvals. All four AI readers had to endorse each recovered record. The input count stays unchanged.

The input column counts distinct review texts within a game, individual news items, posts or articles. An article can supply several rules. Coverage and publication counts cannot be added across units. The index also has 19 early research plans, excluded from every record count above. The public package contains attributed paraphrases, digests and locators. Source bodies remain private.

## How much did the new review process keep?

![Steam collection and the first v0.5 processing wave](review-pipeline.svg)

The [capture ledger](data/capture-progress.json) counts collection separately from release. The [first queue](data/screen-depth-method.md) drew 252,836 passages from 545,678 distinct reviews. Each came from a different document. Of 78,688 candidates in wave one, 9,402 were reserved for earlier studies and 24,692 stayed outside this draw. Flash received 44,594 passages. It abstained on 9,893 and returned 8,714 unusable drafts. The remaining 25,987 entered source checks. The first checks and second Decision score left 5,537 for another reading. Of 3,723 reaching the scope check, 2,568 passed. The final blind audits withheld 66, leaving 2,502 new observations. [Why we changed the second classifier](data/index-ablation.md) · [Where player actions were lost](data/player-actions.md)

The [earlier study](data/review-loss.md) used 113,151 sampled passages and two updates. The new production batches examined **44,594 review passages**, including 1,334 diagnostic controls. 2,568 proposals survived the model checks. The release added **2,502** after the blind audits and duplicate checks. Some passages come from reviews sampled in the earlier study. Never add these two draw sizes to estimate unique coverage.

| Review batch | Examined | Controls included | Passed model checks | Individually endorsed and kept | All kept |
| --- | ---: | ---: | ---: | ---: | ---: |
| [breadth-a](../../eval/v05/reviews/breadth-a/manifest.json) | 2,358 | 1,334 | 53 | 48 | 48 |
| [breadth-b](../../eval/v05/reviews/breadth-b/manifest.json) | 1,536 | 0 | 136 | 121 | 121 |
| [breadth-c](../../eval/v05/reviews/breadth-c/manifest.json) | 1,536 | 0 | 150 | 141 | 141 |
| [breadth-d](../../eval/v05/reviews/breadth-d/manifest.json) | 1,536 | 0 | 121 | 105 | 105 |
| [reach](../../eval/v05/reviews/reach/manifest.json) | 8,192 | 0 | 650 | 154 | 644 |
| [remainder](../../eval/v05/reviews/remainder/manifest.json) | 29,436 | 0 | 1,458 | 145 | 1,443 |

Of the new review notes, **714** received two individual AI endorsements. **1,788** came from batches that passed a sample audit and were outside the sample. These judgments do not establish that an observation is universally true. The first breadth panel included controls in its eligibility test. Later controls are diagnostic. The [two-cutoff experiment](data/production-cost.md) and [held-out replication](data/index-ablation.md) explain the change to the [single-screen procedure](../../research/data_recovery/screen-path-plan.md).

## How uneven is coverage?

[![How many games have zero, one, two to nine or ten or more review notes at each capture depth?](review-depth.svg)](games.csv)

2,165 titles had at least 100 review texts in the capture for this edition. Of these, 718 have at most one indexed review note, including 273 with none. The chart combines differences in sampling, screening and source content. It cannot tell us which unexamined reviews would have qualified.

[Look up all 7,300 games](games.csv) by title or Steam AppID. For each game, `previous_notes` includes both v0.4 review updates. Add `added_paired` and `added_cohort` to get `review_notes`. The last three columns cover separate sources. A game can have an announcement, discussion or rule without an indexed review.

1,759 titles gained a review note, **489 for the first time**. 1,401 titles gained a previously unseen review topic. The median is 1 review note per game. 2,729 games have none, 1,838 have one, 2,375 have two to nine and 358 have ten or more. A title without a note may still have captured text or evidence from another source.

| Discovery group | Games | Texts | Review notes | Added | Titles with notes | First note | New topic |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Roguelike deckbuilding | 1,244 | 108,040 | 7,158 | 350 | 735 | 6 | 119 |
| Puzzles and matching | 1,244 | 127,878 | 2,372 | 619 | 983 | 140 | 366 |
| Casual management | 1,244 | 96,838 | 1,927 | 494 | 755 | 112 | 292 |
| Idle and incremental | 1,244 | 106,375 | 2,218 | 657 | 917 | 144 | 389 |
| Arcade and reaction | 1,244 | 68,614 | 1,670 | 262 | 729 | 60 | 158 |
| Cards, dice and board games | 1,080 | 37,933 | 1,005 | 120 | 452 | 27 | 77 |

Discovery groups describe how titles entered the catalog. They are not a guarantee of genre fit. First note and new topic count distinct games. A single player report can suggest a design test. It cannot identify the effect of a rule change on enjoyment.

## Verify the numbers

Run from the complete checkout with dependencies installed. These commands use the public data offline.

```sh
python -m research.data_recovery.edition coverage --table /tmp/funatlas-coverage.tsv
python -m research.data_recovery.snapshot coverage recheck
python -m research.data_recovery.link_bundle coverage recheck
python -m research.data_recovery.link_report --check
python -m research.data_recovery.overview --check
```

With the web dependencies and Playwright Chromium installed, run `NODE_PATH=web/node_modules node scripts/studio/data_charts.cjs` to check all four charts for clipped labels, text overlaps and network requests.

Combined dataset SHA-256 `1593fdfefccbcbbb16ed57e37e6b45fbc7dee42035ddbd254856b9b8b6430765`.
