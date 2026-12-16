# New Steam review candidates by game

The offline draw selected **53,361 previously unsampled reviews across 4,932 games**. Of those games, 1,612 had no retained Steam review and 1,481 had just one in the [frozen v0.4 parent](metrics.md). The parent includes both historical updates. Selection gives each candidate a place in the review queue. Only later assessment and admission can increase published depth.

## How many games appear early in the queue?

Read the private JSONL from the beginning. Each row represents a distinct review and one contiguous passage. **Zero** and **One** count games by their retained review depth before this draw. **Both languages** and **Both votes** count games represented in both groups within that prefix. A Steam vote describes the whole game and cannot establish the player's opinion of a specific feature.

| First rows | Games | Zero | One | Both languages | Both votes | Most rows per game |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 999 | 990 | 9 | 0 | 0 | 2 |
| 10,000 | 4,481 | 1,612 | 1,481 | 1,050 | 1,428 | 4 |
| 20,000 | 4,932 | 1,612 | 1,481 | 1,754 | 2,342 | 7 |
| 30,000 | 4,932 | 1,612 | 1,481 | 2,014 | 2,634 | 11 |
| 40,000 | 4,932 | 1,612 | 1,481 | 2,116 | 2,729 | 15 |
| 53,361 | 4,932 | 1,612 | 1,481 | 2,173 | 2,766 | 20 |

The first 10,000 rows include 4,444 from games with zero retained reviews and 3,289 from games with one. By 20,000 rows every game with a selected candidate has appeared. Further rows deepen coverage within games. Across the whole draw, 673 games supply only one candidate and 1,514 reach the limit of 20.

| Cohort | Reviews | Games | Zero | One | Chinese reviews | Negative Steam votes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Deckbuilder | 2,791 | 535 | 40 | 53 | 915 | 724 |
| Puzzle | 15,705 | 1,178 | 371 | 392 | 3,645 | 2,159 |
| Management | 10,702 | 832 | 301 | 260 | 2,523 | 3,047 |
| Idle | 13,185 | 1,100 | 390 | 386 | 3,364 | 3,968 |
| Arcade | 7,015 | 826 | 319 | 262 | 1,236 | 1,605 |
| Tabletop | 3,963 | 461 | 191 | 128 | 496 | 1,046 |
| All games | 53,361 | 4,932 | 1,612 | 1,481 | 12,179 | 12,549 |

Of 41,182 English candidates, 31,046 came from positive reviews and 10,136 from negative ones. For Simplified Chinese the counts were 9,766 and 2,413. Uneven capture, earlier sampling and the language rules all affect this mix. These figures cannot estimate player prevalence or independent authors.

## What was excluded?

The [private index](../passage-index.md) contains 2,001,901 overlapping windows from 334,091 unchanged reviews. The [earlier coverage audit](../passage-depth.md) counted 244,354 usable review documents outside the three historical draws and the retained set. Each document there is a game and a full SHA-256 review-body digest.

The [sampler](../../../scripts/studio/field/coverage_draw.py) resolves all 113,151 historical review selections against the capture, including rejected and edited reviews and older named sources. It excludes previously seen bodies across games, retained sources, earlier source aliases, all ten maker follow-up selections and the development and prospective supplements. It also excludes every document in the two private candidate pools, including leads rejected before extraction. The 720 development and 1,077 prospective slots cover 1,667 distinct review hashes in total. These sets overlap.

The sampler conservatively blocks matching 14-hex-digit source prefixes and 10-hex-digit historical passage prefixes. It checks the full historical source digests within each game and rejects ambiguous keys. It also tracks exact selected body and passage hashes across games. After historical and panel exclusions, 242,948 reviews remained. In the fixed cohort and app traversal order, 55 more documents repeated a body already selected for another game. That left 242,893 reviews across 6,220 games. The window rules yielded 80,837 candidate documents. The per-game ranking and limit reduced those to 53,361. Of the 2,379 games with zero retained reviews and a fresh source, 767 supplied no passage meeting the selection rules.

## How the queue is ranked

The [ranking code](../../../scripts/studio/field/coverage_draw_rank.py) looks for an action near a concrete element of play and separate language about a result, a reaction, a constraint or a linked condition. For English, the two distances are eight and nineteen word positions. For Chinese, they are fourteen and thirty-four character positions. The score rewards local combinations, first-person language and circumstances. It discounts promotional language and very long passages, and rejects common technical support complaints. A score below 27 drops the passage. Only the strongest eligible window per document competes, with ties following index order. A result or reaction cue appeared near the action in 48,511 selected windows, a conditional or linking cue in 45,132, and a first-person cue in 35,253. These counts overlap.

Within a game, earlier selections reduce the bonus for repeating a language, vote or mechanism family. The closest already selected wording also reduces priority. A candidate drops out when at least 72% of the smaller set of English word triples or Chinese four-unit sequences overlaps an earlier selection. Across games, all selected body hashes and passage hashes are distinct. One pair from different games matches after Unicode normalization, case folding and removal of punctuation and spacing.

Across games, a lower ordering value comes first. Each additional rank costs 15 points. Existing depth adds 16 times the base-two logarithm of one plus the capped depth, rounded to the nearest integer. Depth includes approved exploratory additions and stops increasing the penalty after 20 reviews. Each doubling of the candidate supply costs another two points, up to twelve. The passage score reduces that total. Each new rank follows the previous rank by at least one point. Full body hashes break ties. No genre gets a reserved share.

These rules are retrieval heuristics. Nearby words can be unrelated, and unusual wording can escape the filter. The score cannot certify an event, a causal link, a first-person experience or a feature-level opinion. Keep all passages private and check any proposed observation against its original source.

## Reproduce and verify offline

From the repository root, use the pinned capture, the completed private index, and all 50 private lead files. No credentials or network access are needed. The second command repeats the entire draw and compares the file byte for byte. The tests use invented examples.

```sh
umask 077
env -i PATH=/usr/bin:/bin LANG=C.UTF-8 .venv/bin/python -B -m scripts.studio.field.coverage_draw
env -i PATH=/usr/bin:/bin LANG=C.UTF-8 .venv/bin/python -B -m scripts.studio.field.coverage_draw --verify
.venv/bin/python -m pytest -q tests/studio/test_coverage_draw.py
```

Each game is processed against its own archived pages. The sampler checks index and capture hashes, released catalog membership, channel, language and matching creation and update times. It reconstructs every selected source, recalculates the exact UTF-8 slice and verifies that the passage still passes the original window and safety rules. The global sort holds only ranked selections beyond the current game. A single-process run took about 160 seconds and peaked at 280 MiB of resident memory.

The owner-only file `.cache/v05-data/raw/coverage.jsonl` is 43,107,419 bytes. Its SHA-256 is `1bf9ea6938a657dc9afd843222ab943cf48666451c709d4453ae85d85712ee9e`. The index manifest SHA-256 is `bffed4ed28be519df273127e35158a5297e1635c80b2e73c7e6867639526de5a`. Do not publish the private file, include it in release bundles or print its contents.
