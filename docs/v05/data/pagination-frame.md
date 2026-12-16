# Which games could gain from deeper Steam review pages?

The [queue](pagination-frame.tsv) covers **2,650 full recent pages across 2,042 of 7,300 games** in the 15 December 2026 capture. Of the 3,218 games with no retained Steam review, 490 qualify (15.2%). Another 526 qualifying games had one. The first **1,016** rows reach each of these games once across all six discovery cohorts. Here, depth counts retained Steam review documents per game in the [v0.4 parent with both historical updates](metrics.md).

**One further page per stream could return 0 to 265,000 rows.** A stream is one game in English or Simplified Chinese. This bound assumes the same limit of 100 per page and excludes all new vote filters, announcements, games and languages. The ceiling for three further pages each is 795,000 rows. A full page can end exactly at the last review. Short responses, boundary repeats, previous vote samples, edits and duplicated bodies can all reduce yield. There is no positive lower bound on new documents or publishable observations.

## Where would another page help?

The queue reaches **1 of 3,251 games** with fewer than ten usable reviews outside the historical draws and retained set. Across all eligible games there are already 179,791 such documents. Deeper pages would mainly target games that already have substantial material. The 5,258 games outside this queue include 2,728 with no retained Steam review. A short page alone cannot establish that all historical reviews have been found.

**Eligible** counts games with a recent page that received 100 rows before local checks. **Both** counts eligible games where both languages filled. The language columns count full streams. **Captured** and **Supply** count documents across all review samples of eligible games, once per game and body. Supply counts usable documents outside the [frozen parent and its three draws](../passage-depth.md). It predates the [later candidate draws](coverage-extension.md) and includes material those draws may already cover.

| Plan | Games | Eligible | Both | English | Chinese | Streams | Captured | Supply |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Light | 5,656 | 1,472 | 329 | 1,369 | 432 | 1,801 | 209,017 | 111,614 |
| Depth | 400 | 286 | 156 | 279 | 163 | 442 | 104,568 | 52,192 |
| Original | 1,244 | 284 | 123 | 249 | 158 | 407 | 86,563 | 15,985 |

| Cohort | Games | Eligible | Both | English | Chinese | Streams | Captured | Supply |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Deckbuilder | 1,244 | 284 | 123 | 249 | 158 | 407 | 86,563 | 15,985 |
| Puzzle | 1,244 | 529 | 171 | 504 | 196 | 700 | 93,531 | 50,674 |
| Management | 1,244 | 416 | 132 | 390 | 158 | 548 | 76,964 | 42,340 |
| Idle | 1,244 | 445 | 107 | 401 | 151 | 552 | 76,055 | 39,362 |
| Arcade | 1,244 | 256 | 59 | 245 | 70 | 315 | 44,470 | 20,231 |
| Tabletop | 1,080 | 112 | 16 | 108 | 20 | 128 | 22,565 | 11,199 |
| All | 7,300 | 2,042 | 608 | 1,897 | 753 | 2,650 | 400,148 | 179,791 |

| Parent depth | Games | Eligible | Both | English | Chinese | Streams | Captured | Supply |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 3,218 | 490 | 105 | 456 | 139 | 595 | 68,865 | 35,649 |
| 1 | 1,992 | 526 | 109 | 486 | 149 | 635 | 74,683 | 39,995 |
| 2 | 970 | 338 | 88 | 317 | 109 | 426 | 54,362 | 29,739 |
| 3–4 | 505 | 200 | 62 | 186 | 76 | 262 | 37,104 | 19,933 |
| 5–9 | 277 | 169 | 62 | 156 | 75 | 231 | 49,591 | 22,392 |
| 10+ | 338 | 319 | 182 | 296 | 205 | 501 | 115,543 | 32,083 |

| Supply per game | Games | Eligible | Both | English | Chinese | Streams | Captured | Supply |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 1,073 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 1–9 | 2,178 | 1 | 0 | 1 | 0 | 1 | 94 | 5 |
| 10–49 | 2,067 | 312 | 15 | 273 | 54 | 327 | 46,852 | 11,581 |
| 50–99 | 1,459 | 1,216 | 236 | 1,138 | 314 | 1,452 | 198,346 | 87,041 |
| 100+ | 523 | 513 | 357 | 485 | 385 | 870 | 154,856 | 81,164 |

## What was captured?

The [sampling ledger](../../../eval/v04/field/sampling.jsonl) records 16,922 review pages with 597,497 rows, including 14,600 recent pages with 451,605 rows. The full recent pages received 265,000 rows. Of these, 264,369 survived input checks and 261,594 contributed distinct documents. Full and short recent pages together supplied 447,345 documents. Vote-filtered pages supplied 98,333 more after overlap removal.

Of the 2,650 full streams, 849 also had vote-filtered pages in the same language. Those pages contributed **97,805 distinct documents** beyond the recent pages. A later request for older rows might encounter those documents again. These counts do not establish which rows a future page would return.

Replaying the private capture and index reproduced every field of the [game ledger](../passage-depth.tsv) for all 7,300 games. After within-game identity and body checks, 545,678 distinct documents remained. Of these, 471,970 had matching creation and update times, and 334,091 had a searchable passage. The historical draws sampled 113,151 documents. The parent retained 13,848, including older sources. These sets overlap. Counts cannot identify independent authors or predict how often a design problem occurs.

## How to use the queue

608 games qualified in both languages. The first pass takes one stream per eligible game, preferring the language with fewer distinct documents across the existing recent and vote samples. The second pass takes the remaining languages. Each pass starts with the weakest qualifying game in each available cohort. It then visits increasing parent depth, cycling through cohorts at each depth. Within a cohort and depth, smaller supply comes first. Fixed SHA-256 tie breaks make the ordering repeatable. The [JSON](pagination-frame.json) includes counts by capture size and the language and cohort mix of each prefix.

| First streams | Games | Zero retained | One retained | Chinese streams | Maximum rows |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 6 | 6 | 5 | 1 | 0 | 600 |
| 100 | 100 | 99 | 1 | 9 | 10,000 |
| 500 | 500 | 490 | 10 | 118 | 50,000 |
| 1,000 | 1,000 | 490 | 510 | 218 | 100,000 |
| 1,016 | 1,016 | 490 | 526 | 228 | 101,600 |
| 2,042 | 2,042 | 490 | 526 | 593 | 204,200 |
| 2,650 | 2,042 | 490 | 526 | 753 | 265,000 |

The [TSV](pagination-frame.tsv) uses one-based `ordinal`, Steam `app`, `language` (`english` or `schinese`), `genre`, parent `depth` and sampling `plan`. The game-level counts `captured_docs`, `usable_docs` and `supply` repeat on bilingual titles. Supply is usable minus sampled usable minus legacy usable documents. `language_docs` counts distinct documents in that language. `recent_kept` counts stored page rows and `recent_docs` counts distinct contributions. `page_sha256` covers the complete stored page.

**Treat `min_created` as a navigation hint.** It gives the oldest stored creation time in Unix seconds before deduplication. The capture did not retain an API cursor. Rejected rows have no stored timestamps on 541 full pages. One page has multiple records at the oldest second. `oldest_ties` counts rows at that second. Check for boundary overlap, deduplicate against every earlier page and stop on lack of progress. The field cutoff remains 15 December 2026 at 00:00 UTC. A review may have been edited, deleted or reclassified since capture.

## Reproduce offline

Run these commands from the repository root. The first checks the public ledgers, queue order, hashes and generated reports. The second replays the private archive and index and independently derives the timestamps and page hashes. Use `--write` with the private inputs to regenerate all three files.

```sh
.venv/bin/python -B -m scripts.studio.field.pagination_frame
.venv/bin/python -B -m scripts.studio.field.pagination_frame --private
.venv/bin/python -B -m pytest -q tests/studio/test_pagination_frame.py
```

The [selector](../../../scripts/studio/field/pagination_frame.py) exposes `frame()` for the verified queue, `archive_path(app)` for the December capture directory of any catalog game and `row.recent_path()` for the page behind a row. No request to Steam or a model service occurs during either check.
