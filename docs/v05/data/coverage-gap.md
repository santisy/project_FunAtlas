# Which games still lack player review notes?

Of the **2,941 games still without a review note**, **2,584 had at least one eligible passage**
in the original capture. The other 357 had none.

**Before** is the frozen v0.4 parent with both historical updates. **After** includes all
supplements in the [reach edition](../../../eval/v05/editions/reach.json). Review notes
rose from 13,848 to 14,907. They cover **4,359 of 7,300 games**, up from 4,082.
Only Steam reviews count here. Each note comes from a distinct review within a game.

## What was available before the supplement?

| Original review supply | Games | Zero before | Zero after | First note |
| --- | ---: | ---: | ---: | ---: |
| No review rows returned | 235 | 235 | 235 | 0 |
| Rows returned, no text retained at input | 1 | 1 | 1 | 0 |
| Only edited reviews | 45 | 39 | 39 | 0 |
| Unchanged reviews, no eligible passage | 85 | 82 | 82 | 0 |
| Eligible reviews, none drawn | 164 | 156 | 152 | 4 |
| Eligible reviews, partly drawn | 6,063 | 2,229 | 1,958 | 271 |
| Eligible reviews, all drawn | 707 | 476 | 474 | 2 |
| All games | 7,300 | 3,218 | 2,941 | 277 |

Steam returned 597,497 review rows through 15 December 2026 at 00:00 UTC. Input checks
and deduplication left 545,678 reviews, including 73,708 edited reviews. A zero applies
only to the pages and languages collected.

**281 games had no unchanged reviews**, including 236 without captured text.
Unchanged means matching creation and update times. An eligible review also has a
passage accepted by the [index](../passage-depth.md). The last three groups compare
these reviews with the parent's three draws. The parent allowed edits and kept
3,292 edited reviews, so even games with no eligible passage can have notes.

**2,110 games still without notes had eligible reviews outside the parent's draws.**
Later supplements may already have examined those reviews.

### What happened in the original study?

The [study](review-loss.md) used different passage rules. Among the 2,941 games still
empty, 236 lacked captured text, 71 had text but no candidate passage, 127 had
candidates but no draw and **2,507 had draws but no publication**.

Of the 11,627 original draws for those 2,507 games, 4,858 stopped at extraction,
2,656 failed the source check and 2,115 had unresolved topics or fields.
Those decisions apply to the sampled passages. The counts cannot tell us which
other passages would support a useful observation.

## Where is evidence thin?

The first six rows group games by discovery genre. The next five regroup the same
games by original captured review count, including edits. **Usable but empty** counts
games with eligible text and zero notes after the supplements. **One note** and
**With report** also refer to the resulting edition.

| Genre or capture size | Games | Zero before | Zero after | Usable but empty | One note | With report | New topic |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Arcade | 1,244 | 575 | 531 | 518 | 381 | 408 | 106 |
| Deckbuilder | 1,244 | 515 | 510 | 316 | 174 | 567 | 41 |
| Idle | 1,244 | 471 | 402 | 402 | 399 | 490 | 194 |
| Management | 1,244 | 601 | 538 | 478 | 332 | 439 | 168 |
| Puzzle | 1,244 | 401 | 328 | 327 | 399 | 560 | 192 |
| Tabletop | 1,080 | 655 | 632 | 543 | 251 | 263 | 56 |
| 0 captured | 236 | 236 | 236 | 0 | 0 | 0 | 0 |
| 1 captured | 287 | 265 | 264 | 171 | 23 | 14 | 1 |
| 2–9 captured | 1,315 | 950 | 942 | 914 | 311 | 181 | 9 |
| 10–99 captured | 3,297 | 1,252 | 1,101 | 1,101 | 1,087 | 1,298 | 377 |
| 100+ captured | 2,165 | 515 | 398 | 398 | 515 | 1,234 | 370 |
| All games | 7,300 | 3,218 | 2,941 | 2,584 | 1,936 | 2,727 | 757 |

Games with unchanged text but no published note fell from **2,943 to 2,666**.
Among games with ten or more eligible reviews, 1,219 still have no note and
1,404 have one. Of those with none, 1,148 were in the light plan, which
drew at most six passages per game. Different budgets and review supply limit
genre comparisons.

## Which games gained evidence?

Columns **0** through **10+** count games by their final number of review notes.
The gain columns overlap.

| Parent notes | Games | 0 | 1 | 2–9 | 10+ | Gained notes | Gained reports | New topic |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 3,218 | 2,941 | 253 | 24 | 0 | 277 | 195 | 277 |
| 1 | 1,992 | 0 | 1,683 | 309 | 0 | 309 | 220 | 261 |
| 2–9 | 1,752 | 0 | 0 | 1,744 | 8 | 311 | 220 | 202 |
| 10+ | 338 | 0 | 0 | 0 | 338 | 51 | 41 | 17 |
| All games | 7,300 | 2,941 | 1,936 | 2,077 | 346 | 948 | 676 | 757 |

Review notes include reports, reactions and attributions. Games with at least
one `report` rose from 2,304 to 2,727. Reports can describe a rule or an experience.
**892 games gained a report or a new topic**, counting each game once. The
757 games with new topics gained 808 distinct game-topic pairs absent from
their parent review notes. These counts cannot establish player consensus or
verify current game rules.

## Reproduce offline

The [diagnostic](../../../research/data_recovery/coverage_gap.py) joins the public
[study counts](review-loss.tsv) and [passage counts](../passage-depth.tsv) to the
[edition replay](../../../research/data_recovery/edition.py). It keeps the original
supply fixed even for editions that add older pages. The public files support
count checks. Rechecking passage eligibility requires the private capture.

From the repository root, run the following commands with development dependencies installed.

```sh
.venv/bin/python -m research.data_recovery.coverage_gap reach --check
.venv/bin/python -m research.data_recovery.coverage_gap reach --json
.venv/bin/python -m pytest -q tests/studio/test_coverage_gap.py
```

Use the edition name alone to print tables for any [named review edition](../../../eval/v05/editions).
For a single game, add `--app` followed by its Steam app number from the
[title lookup](../../v04/reviews.csv). The output includes the supply group
and original screening outcomes without titles, identifiers or review text.
