# What can a reference support?

The 15 December snapshot contains 7,300 catalog entries. Its 20,114 records include 717 store leads and 19,397 non-store notes. A record may describe one narrow action. Multiple actions can share a document. The companion can cite 19,329 notes about 4,912 games from 18,989 distinct document digests. It indexes 16,355 review notes, 205 discussion notes, 2,307 change notes and 462 wiki rules. The export preserves the original snapshot separately from this selection. [Counts by group, question and source](census.json) use one primary group per game. Design topics overlap.

Coverage is uneven. The 16,355 review notes cover 4,573 games. The mean is 3.58 and the median is two among these titles. Exactly 1,836 games have one review note and 358 have ten or more. Counting all kinds of references together, 1,752 of the 4,912 games still have just one note. For any mechanic, look at which accounts describe the decision a player actually faced. A game with a single note supports a very narrow comparison.

| Group | Catalog | With references | At least two source roles | With a checked link | References |
| --- | ---: | ---: | ---: | ---: | ---: |
| Roguelike deckbuilding | 1,244 | 802 | 268 | 41 | 7,955 |
| Puzzles and matching | 1,244 | 1,020 | 195 | 23 | 2,820 |
| Casual management | 1,244 | 827 | 210 | 9 | 2,518 |
| Idle and incremental | 1,244 | 977 | 220 | 5 | 2,903 |
| Arcade and reaction | 1,244 | 783 | 106 | 9 | 1,952 |
| Cards, dice and board games | 1,080 | 503 | 63 | 4 | 1,181 |

## From a note to a question

1. Resolve the statement, source role, game, source date, retrieval date, document digest and normalized span. Treat a player's report as a single account. Only the developer notes have a version label. A label may describe a dated announcement. A player's exact build can remain unknown.
2. Read the stated limit. In the 16,560 player notes only 608 have both structured condition and response fields. Another 58 have a condition alone, 1,908 have a response alone and 13,986 have neither. The wording can contain more. Do not synthesize missing fields or estimate sentiment proportions. Keep observed behavior distinct from a reported feeling.
3. Follow a checked link when available. There are 140 rule and player pairs, 35 pairs of differing reactions and one player and change pair. Each pair concerns a shared operation within a title and cites distinct document digests. This does not establish the same build, independent people or causation. There are 17 bounded developer motive annotations, four scope notes and three prior-state annotations. A patch by itself does not explain why the team made a change.
4. The [ten design questions](../../scripts/companion/tradeoffs.json) group twenty existing topics. Each suggests a possible benefit, cost, other explanation and discriminating test. For example, after automatic production starts, try waiting and two different plans from the same queue. These prompts are editorial. A topic match cannot verify a benefit or tell a game maker which edit to ship.

## Losses and checks

A fresh local check against normalized private source bytes reproduced the [previous integrity record](../decision_evidence/evidence/integrity.json). It matched 19,396 of 19,397 source spans. The unchanged original snapshot still includes the unmatched announcement row `obelisk-patch05-b`. It cannot enter companion results. Anyone with the released bundle can verify hashes, membership and relationships. Repeating the byte check requires the private originals. Hash equality cannot certify a paraphrase.

The prior screen withheld another 472 statements. Its privacy and instruction filters can match benign hyphenated phrases. In a [masked reading](audit-plan.md), one AI reader saw 96 published English paraphrases in shuffled order. The reader labeled 30 of 48 held and 25 of 48 included statements as describing a concrete event. The other 41 named a mechanic. [Labels and IDs](audit.json) are recorded. Wording could give the screen away. No inference about safety, the full population, the original translation or unseen extraction losses follows.

A separate [complete reading of the 415 held player paraphrases](review.py) kept ten on hold for potentially sensitive or ambiguous wording. The [local decisions](../../scripts/companion/reviewed.tsv) bind each key to its exact document, span, text and limit. This admits 405 statements from the already published data to the local index and adds 43 titles. The original research view and the hosted screen stay unchanged. Ten player notes, 57 other screened notes and the unmatched announcement remain outside the index. The full view has 340 additional rows from already represented documents, two additional rows with repeated normalized statements and no repeated span digests. A second mention in the same document adds no independent corroboration.

## Reproduction

Run from a checkout with the locked Python dependencies. The first command creates a new directory. The second rebuilds all bytes and refuses changed, missing or extra files. The tests also reconstruct both review panels and check all links and foreign keys.

```sh
uv run --frozen python -m scripts.companion.export
uv run --frozen python -m scripts.companion.export --check
uv run --frozen pytest -q tests/companion/test_knowledge.py
```

The public-only exporter rejects projects with an applied local delta. No local game builds or review queues belong in the export. A downstream client can forward anything it reads to its own provider.
