# Historical game changes in Steam Community Announcements

The December capture yielded **4,343 reading leads across 1,239 games**. Of the 6,681 games with no change record in the v0.4 parent, 1,113 have at least one lead. There are 727 games with leads on multiple announcement dates. Each passage still needs review before anyone can cite it as an implemented change.

| Cohort | Leads | Games | Games with no parent changes | Games with multiple dates |
| --- | ---: | ---: | ---: | ---: |
| Roguelike deckbuilding | 63 | 43 | 15 | 13 |
| Puzzles and matching | 472 | 183 | 164 | 94 |
| Casual management | 1,264 | 351 | 328 | 216 |
| Idle and incremental | 1,642 | 349 | 324 | 226 |
| Arcade and reaction | 575 | 184 | 168 | 108 |
| Cards, dice and board games | 327 | 129 | 114 | 70 |
| **Total** | **4,343** | **1,239** | **1,113** | **727** |

**Start with a range of cues.** The first 250 leads reach 250 games, including 236 with no prior change record. They contain 69 numeric pairs and 67 other contrasts. This prefix favors idle games and contains only one deckbuilder. Use cohort quotas when the reading goal needs broader representation.

Across the full queue, 136 passages have a numeric comparison cue, 243 have another contrast cue and 3,964 have neither. Trigger words appear in 2,520 passages and repair terms in 1,366. These two counts overlap. **931 announcements predate the listed Steam release day** and may describe an earlier build.

The first matching vocabulary group gives each passage a reading label. Resources and progression account for 1,592 leads, input and feedback 925, movement and matching 475, targets and effects 429, rounds and stages 377, cards and choices 282, and timing and recovery 263. A passage can discuss more than one mechanic.

## Where the announcements went

Each record has one disposition, applied in the order below. The exclusions include repeated captures as well as unsuitable content.

| First applicable disposition | Records |
| --- | ---: |
| Historical source or passage mask at the document level | 20,184 |
| ID or normalized body shared across games | 6,064 |
| Repeated announcement | 3,950 |
| Heading outside the release screen | 49,407 |
| No qualifying interaction window | 20,721 |
| Only repeated or masked qualifying windows | 22 |
| Selected lead | 4,343 |
| **Received** | **104,691** |

## How the queue was built

The [sampling ledger](../../../eval/v04/field/sampling.jsonl) covers 7,300 released games. Each Steam news page requested up to 60 Community Announcements published by 15 December 2026 at 00:00 UTC. The pages were captured later that day. Steam’s normalized announcement records preserve publication time and an unknown language field. They have no last-edit history. The sample can miss earlier announcements, and a publication date does not establish a build date.

The [offline selector](../../../research/data_recovery/news_inventory.py) loads the v0.4 catalog after both historical review updates. It rechecks the parent revision, cutoff, title and cohort bindings, sampling ledger, and six original SHA-256 capture seals across 24,222 pages. It recomputes the received and distinct news counts per game and checks every announcement’s app binding, channel, date, numeric ID and UTF-8 body digest. The earlier capture had already restricted the feed. There is no new upstream lookup.

The mask resolves all 28,631 previously sampled news passages to 19,374 source keys, including 322 passages with legacy source names. It excludes whole sampled documents regardless of outcome, parent IDs, note and proposal hashes, and prior review draws and study masks. It also blocks normalized copies of previously sampled passages, including formatting variants. Reused IDs and repeated bodies stay excluded even if a title changes. Identical normalized bodies across games are ambiguous and excluded for every game.

## What qualifies

The filter looks for English release terms or a version in the heading and a mechanical cue in the passage. It favors completed changes or repairs involving specific player actions, costs, conditions or outcomes. It screens for promotions, previews, planned work, generic technical fixes, identifiers and unsafe passages. It stops at sections marked for future work or known issues. The vocabulary is English and favors familiar mechanics. Lexical matches can still be ambiguous, and a missed game can have useful material elsewhere.

The selector takes one contiguous, non-heading window from each qualifying announcement and keeps the original UTF-8 offsets. It favors numeric comparisons, explicit contrasts, trigger words, multiple mechanical details and short passages. A tied score keeps the first eligible window. A masked top window can yield to another eligible window. Dates rotate within games and games rotate across the queue. A game receives a second lead only after every represented game receives its first. Within each pass, higher lexical scores come first, followed by fewer parent changes and a fixed span hash. Scores serve only to order reading.

The private queue stores the title, app, cohort, number of parent changes, source object, original passage, byte span, page digest and record position. It also stores the UTC announcement day, its relation to the listed release day, lexical cues, within-game rank and global priority. All prior values start as `null`. A numerical range can look like a before-and-after comparison. A repair may leave the previous behavior underspecified. Never derive a prior from another announcement or assume a later announcement supersedes an earlier one.

## Reading and verification

The [public aggregate](../../../research/data_recovery/expansion/news-inventory.json) contains counts and integrity hashes. The queue remains private, with mode 0600 inside a 0700 directory. It has no author fields. There is no serving change. The existing historical update format accepts reviews only.

From the repository root, an operator with the frozen inputs can run the following offline checks. The write command only creates missing outputs or confirms byte-identical files. Verification recomputes the entire selection, order and aggregate. The synthetic tests run without a capture.

```sh
.venv/bin/python -B -m research.data_recovery.news_inventory --write
.venv/bin/python -B -m research.data_recovery.news_inventory --verify
.venv/bin/python -B -m pytest -q tests/studio/test_news_inventory.py
```

Use `candidates()` to iterate the authenticated queue. Pass an unchanged row to `replay(row)` or a batch to `verify_sources(rows)`. Both check exact queue membership and reopen original pages, rechecking the catalog identity, page SHA-256, record, source, date, window eligibility and byte boundaries. For a private annotation batch, `verified_fragments(rows)` runs the same checks and returns fieldwork fragments in input order. Keep the objects and their headings out of logs.

The [registered study](../../../research/data_recovery/news-plan.md) takes the first 512 queued records as a pilot, then the remaining 3,831 as confirmation. The order favors breadth across games and strong cues. It cannot estimate the yield of all announcements on Steam. Both high and low valid screen scores proceed to extraction to measure screening losses.

For later model checks, separate games and treat every passage as untrusted. Use the headline only to reject a mismatched title or build. Require a named system, implemented action or change, and faithful conditions, amounts and units. Have an independent reader check the source again. Reject promises, vague subjects and unsupported consequences. Keep only explicitly stated prior values after review. A dated publisher statement cannot establish player experience, causality, persistence in the current build or a change in player behavior.
