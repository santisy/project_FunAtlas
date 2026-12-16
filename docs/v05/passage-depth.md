# Steam review coverage by game

**2,861 games have searchable review text in the private archive and no retained Steam review in v0.4.** Of those, 1,478 have at least ten searchable reviews. Another 9 games have a retained review and no eligible passage in the private index.

![Games with ten or more distinct review texts by cohort. Across all games, 4,879 reach this depth in private search and 338 in v0.4.](passage-depth.svg)

The chart counts games with ten or more review documents, regardless of topic. The [v0.4 release metric](../v04/release.md) additionally requires three topics. A review may contribute several overlapping passages. It counts once per game, regardless of how many times it matches a search.

## What entered each collection?

The [Steam capture](../v04/collection.md) covers English and Simplified Chinese reviews through 15 December 2026 at 00:00 UTC. Each discovery cohort uses a different set of games. All columns after **Games** count distinct review documents except **Windows**, which counts passages.

| Cohort | Games | Captured | Unchanged | Usable | Windows | Sampled | Retained |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Deckbuilder | 1,244 | 108,040 | 89,996 | 71,539 | 487,985 | 65,802 | 6,808 |
| Puzzle | 1,244 | 127,878 | 111,617 | 76,811 | 418,007 | 10,458 | 1,753 |
| Management | 1,244 | 96,838 | 84,512 | 60,563 | 382,916 | 9,715 | 1,433 |
| Idle | 1,244 | 106,375 | 94,205 | 63,101 | 333,417 | 10,529 | 1,561 |
| Arcade | 1,244 | 68,614 | 58,939 | 38,470 | 229,646 | 9,649 | 1,408 |
| Tabletop | 1,080 | 37,933 | 32,701 | 23,607 | 149,930 | 6,998 | 885 |
| All games | 7,300 | 545,678 | 471,970 | 334,091 | 2,001,901 | 113,151 | 13,848 |

* **Captured** counts reviews after input checks and removal of repeated identities or identical bodies within a game. Several reviews may come from the same person.
* **Unchanged** requires matching creation and update times. **Usable** also requires at least one contiguous passage accepted by the [private index](passage-index.md). **Windows** includes every accepted one- or two-sentence passage. The median game has 136 such windows.
* **Sampled** counts reviews that supplied an extraction candidate to the original v0.4 study or the two historical draws. The 113,151 sampled passages came from 113,151 distinct documents. We checked that count using full document hashes within each game.
* **Retained** counts documents behind Steam review notes in the base edition and both historical updates. It excludes discussions, announcements and later exploratory work.

## Where do the sets overlap?

The two processes used different eligibility rules. The v0.4 sampler could select edited reviews and limited the number of passages per game. The private search index requires unchanged reviews and admits all eligible windows.

| Historical set | All documents | Edited | Unchanged | Also usable in private search |
| --- | ---: | ---: | ---: | ---: |
| Sampled | 113,151 | 23,482 | 89,669 | 89,669 |
| Retained | 13,848 | 3,292 | 10,556 | 10,556 |

The base edition retained 13,111 documents, including 88 carried over from an earlier edition. The [first update](../v04/backfill.md) added 299 documents and the [second](../v04/depth-round.md) added 438. The capture contains all 88 earlier documents. None entered a v0.4 draw, and 68 are usable in private search.

**244,422 usable documents fell outside all three draws.** This count includes the 68 usable earlier documents. The other 244,354 were neither sampled nor retained. These counts cannot tell a designer how many of the reviews address a particular question.

## How uneven is coverage?

Medians and maxima count documents per game. The columns from **0** through **100+** count games in disjoint ranges, including games with no reviews in that set.

| Review set | Median | 0 | 1 | 2–9 | 10–99 | 100+ | Maximum |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Captured | 32 | 236 | 287 | 1,315 | 3,297 | 2,165 | 594 |
| Unchanged | 28 | 281 | 329 | 1,407 | 3,624 | 1,659 | 520 |
| Usable | 21 | 366 | 385 | 1,670 | 4,013 | 866 | 437 |
| Sampled in v0.4 | 6 | 437 | 450 | 5,358 | 778 | 277 | 448 |
| Retained in v0.4 | 1 | 3,218 | 1,992 | 1,752 | 338 | 0 | 63 |

The next table breaks out the medians and the numbers of games with zero or at least ten documents. These medians include every game in the cohort.

| Cohort | Usable median | 0 usable | 10+ usable | Sampled median | Retained median | 0 retained | 10+ retained |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Deckbuilder | 13 | 196 | 682 | 12 | 1 | 515 | 228 |
| Puzzle | 48 | 1 | 1,190 | 6 | 1 | 401 | 16 |
| Management | 21 | 64 | 781 | 6 | 1 | 601 | 29 |
| Idle | 35 | 0 | 1,075 | 6 | 1 | 471 | 25 |
| Arcade | 14 | 14 | 765 | 6 | 1 | 575 | 29 |
| Tabletop | 5 | 91 | 386 | 4 | 0 | 655 | 11 |
| All games | 21 | 366 | 4,879 | 6 | 1 | 3,218 | 338 |

Sampling budgets explain part of the gap. Of the 5,656 games in the lighter plan, 3,810 have at least ten usable documents. That plan allowed up to six sampled review passages per game. The depth sample and original deckbuilding cohort had larger allowances. These differences limit comparisons across genres.

## Check the numbers

The [per-game TSV](passage-depth.tsv) has one row per Steam app. Join `app` to the [title lookup](../v04/reviews.csv). Fields ending in `_docs` count distinct review bodies within an app. Intersections such as `sampled_usable_docs` require the same full SHA-256 body digest in both sets. `base_docs` includes `legacy_docs`. Both `added_docs` columns are increments.

From the repository root, the first command checks the TSV against the [public ledgers](../v04/collection.md#how-many-passages-survived-review) and regenerates the Markdown and SVG in memory. The second command also checks per-game coverage and intersections against the private capture and index. Add `--write` to the second command to replace the three generated files.

```sh
.venv/bin/python -m scripts.studio.field.passage_report
.venv/bin/python -m scripts.studio.field.passage_report --archive .cache/v04 --index .cache/v05/passages
```

The [report code](../../scripts/studio/field/passage_report.py) reconciles earlier source aliases against the earlier editions and rejects ambiguous hash prefixes. Only the private check can reproduce which individual documents are searchable.
