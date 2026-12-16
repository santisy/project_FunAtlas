# What the optional v0.5 edition contains

**17,397 searchable records across 7,300 catalog games.** The [review edition](../../eval/v05/editions/reach.json) and [change supplement](../../eval/v05/changes/pilot/manifest.json) add 1,059 Steam review notes and 114 historical changes to [v0.4 with both review updates](../v04/updates.md#use-the-two-historical-updates). The cutoff stays at 2026-12-15 UTC. The [install guide](snapshot.md) covers local use and verification.

[How we judge a review](data-methods.md) · [How to verify the counts](#verify-the-numbers)

![Steam review texts, indexed observations, coverage and distribution by game](review-coverage.svg)

## From collection to searchable records

| Source | Collected | Previous index | Added | Current index |
| --- | ---: | ---: | ---: | ---: |
| [Steam reviews](data/capture-depth-method.md) | 545,678 texts | 13,848 | 1,059 | **14,907** |
| [Steam announcements](data/news-changes.md) | 100,022 items | 973 | 114 | **1,087** |
| [Public discussions](../v04/community.md) | 2,740 posts | 205 | 0 | 205 |
| [Wikipedia](../v04/wiki.md) | 266 articles | 481 | 0 | 481 |
| [Store descriptions](../v02/data.md) | Earlier study | 717 | 0 | 717 |
| **Total** | | **16,224** | **1,173** | **17,397** |

The input column counts distinct review texts within a game, individual news items, posts or articles. An article can supply several rules. Coverage and publication counts cannot be added across units. The index also has 19 early research plans, excluded from every record count above. The public package contains attributed paraphrases, digests and locators. Source bodies remain private.

## How much did the new review process keep?

The [earlier study](data/review-loss.md) used 113,151 sampled passages and two updates. The new production batches examined **15,158 review passages**, including 1,334 diagnostic controls. 1,110 proposals survived the model checks. The release added **1,059** after the blind audits and duplicate checks. Some passages come from reviews sampled in the earlier study. Never add these two draw sizes to estimate unique coverage.

| Review batch | Examined | Controls included | Passed model checks | Individually endorsed and kept | All kept |
| --- | ---: | ---: | ---: | ---: | ---: |
| [breadth-a](../../eval/v05/reviews/breadth-a/manifest.json) | 2,358 | 1,334 | 53 | 48 | 48 |
| [breadth-b](../../eval/v05/reviews/breadth-b/manifest.json) | 1,536 | 0 | 136 | 121 | 121 |
| [breadth-c](../../eval/v05/reviews/breadth-c/manifest.json) | 1,536 | 0 | 150 | 141 | 141 |
| [breadth-d](../../eval/v05/reviews/breadth-d/manifest.json) | 1,536 | 0 | 121 | 105 | 105 |
| [reach](../../eval/v05/reviews/reach/manifest.json) | 8,192 | 0 | 650 | 154 | 644 |

Of the new review notes, **569** received two individual AI endorsements. **490** came from batches that passed a sample audit and were outside the sample. These judgments do not establish that an observation is universally true. The first breadth panel included controls in its eligibility test. Later controls are diagnostic. The [two-cutoff experiment](data/production-cost.md) and [held-out replication](data/index-ablation.md) explain the change to the [single-screen procedure](../../research/data_recovery/screen-path-plan.md).

## How uneven is coverage?

948 titles gained a review note, **277 for the first time**. 757 titles gained a previously unseen review topic. The median is 1 review note per game. 2,941 games have none, 1,936 have one, 2,077 have two to nine and 346 have ten or more. A title without a note may still have captured text or evidence from another source.

| Discovery group | Games | Texts | Review notes | Added | Titles with notes | First note | New topic |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Roguelike deckbuilding | 1,244 | 108,040 | 6,873 | 65 | 734 | 5 | 41 |
| Puzzles and matching | 1,244 | 127,878 | 2,030 | 277 | 916 | 73 | 192 |
| Casual management | 1,244 | 96,838 | 1,655 | 222 | 706 | 63 | 168 |
| Idle and incremental | 1,244 | 106,375 | 1,825 | 264 | 842 | 69 | 194 |
| Arcade and reaction | 1,244 | 68,614 | 1,562 | 154 | 713 | 44 | 106 |
| Cards, dice and board games | 1,080 | 37,933 | 962 | 77 | 448 | 23 | 56 |

Discovery groups describe how titles entered the catalog. They are not a guarantee of genre fit. First note and new topic count distinct games. A single player report can suggest a design test. It cannot identify the effect of a rule change on enjoyment.

## Verify the numbers

Run from the complete checkout with dependencies installed. These commands use the public data offline.

```sh
python -m research.data_recovery.edition reach --table /tmp/funatlas-reach.tsv
python -m research.data_recovery.snapshot reach pilot
python -m research.data_recovery.overview --check
```

Combined dataset SHA-256 `753ad3f5571bfb48d1e2089ffce1c2eaaf5f81a17714d5110c0f28eeb5212c74`.
