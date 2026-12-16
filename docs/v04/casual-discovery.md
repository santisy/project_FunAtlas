# Casual game discovery and loop screening

This snapshot extends the original Steam catalog with five disjoint groups.
Each group has a broader discovery list and an intentionally chosen set of
80 games with a reviewed play loop. The 400 screened titles are included in
the broader list. Count them once. Their store metadata supports discovery.
It cannot establish how players felt, whether a feature caused enjoyment or
how much player evidence survived subsequent review.

## Evidence trail

- [Candidates](../../eval/v04/casual/candidates.jsonl) records the primary group, UTC retrieval
  time and verified Steam listing for each discovery result.
- [Screened catalog](../../eval/v04/casual/catalog.jsonl) contains the exact same rows
  for the selected subset. [Screening ledger](../../eval/v04/casual/screened.tsv)
  attaches an English loop label and an independently worded reason to each AppID.
  Use `https://store.steampowered.com/app/{app}/?l=english` to check the current listing.
- [Facets](../../eval/v04/casual/facets.json) preserves the English Steam labels
  for the 24 anchors and five contextual tags. The six labels shared with the
  original facet file match exactly. Tag order and aggregate filtered review
  counts are copied at verification time. A count is a volume indicator and
  includes no review text, recommendation score or individual player identity.
- Each listing stores the size in UTF-8 bytes and SHA-256 of the normalized
  full description, falling back to the short description if the full field
  is absent. This uses [the existing normalization](../../scripts/studio/discover.py).
  Empty `cues` prevent these metadata rows from becoming evidence passages.
  The short description may also help classify a game and does not change the
  full-description digest. No description is published in either JSONL file.

## Acquisition

Steam supplies all metadata. The source is the [public Steam Web API](https://partner.steamgames.com/doc/webapi_overview),
using the English language and US country context. The client calls three
specific metadata methods on `api.steampowered.com`. It retrieves the English
tag vocabulary with `IStoreService/GetTagList/v1`, discovers ranked titles
with `IStoreQueryService/Query/v1`, then independently verifies groups of
at most 35 AppIDs with `IStoreBrowseService/GetItems/v1`. It makes no Steam
Community requests, store HTML searches, review or news requests, logins,
proxy rotations or requests to third-party data providers. The
[public protocol reference](https://github.com/SteamTracking/Protobufs/blob/master/webui/service_storequery.proto)
helped interpret the request structure. It is a third-party engineering
reference. Valve may change or withdraw these public methods.

The first tag probe with a singular filter key returned unrelated titles.
The production request uses `query.filters` with a separate required clause for
each tag, checks response identity, and rechecks the verified listing.
The query uses sort value 21 with at most 500 results per page.
[Routes and page limits](../../scripts/studio/casual_discovery.py) are fixed.
A result page can overlap others or return fewer visible titles than the
search total. We take the first sighting of each AppID and do not infer
catalog size from reported totals. The Clicker-only query returned zero
matches during acquisition. Idler or Incremental remains required.

The original 1,244 released and 1,289 unreleased AppIDs are all excluded.
Scheduling favors relevant short descriptions and prominent tags, then
higher review counts. The first 70 AppIDs came from an early pass to
ensure recognizable references were checked promptly. They receive the
same final checks. The other queues are interleaved and deduplicated.
The query and verification snapshots can differ even on the same day.

## Eligibility

An application must be visible, released on Steam by 2026-12-15 00:00 UTC,
a base game according to both product fields, and have a positive aggregate
review count. A released Early Access game retains that flag. We filter
obvious demos, prologues, extra content, marketplace drop products, support
tools, mature content and gambling tags. Display titles must pass length,
control-character and spreadsheet prefix checks. The English storefront
and language checks are heuristics. Proper names and transliterations remain.
A game with the original Roguelike Deckbuilder tag is excluded.

[Ordered eligibility rules](../../scripts/studio/casual_catalog_rules.py)
combine Steam tags and gameplay language from the verified English summary
and opening portion of the description. For overlaps the first passing
group below wins. A single game can inform more than one design question.

| Primary group | Steam anchors | Additional requirements |
| --- | --- | --- |
| Idle | Idler, Incremental, Clicker | Idler or Incremental plus language about idle or incremental play and growing, automating or improving something. |
| Management | Management, Time Management, Shop Keeper, Cooking | An operational action near a service, shop, production or time-management cue. Filter large-scale strategy and weak incidental references. |
| Tabletop | Board Game, Tabletop, Card Game, Dice, Solitaire, Mahjong, Chess | Rules for boards, cards, tiles or dice, with stronger requirements for titles without casual context. Exclude deckbuilding, card battlers, trading card games, roguelikes and tool-oriented entries. |
| Arcade | Arcade, Score Attack, Rhythm, Pinball, Runner | Both an arcade or timing cue and action language. Require casual context or pinball. |
| Puzzle | Puzzle, Match 3, Sokoban, Logic, Word Game | Puzzle, matching or problem-solving language. Late tags require more specific cues. |

Casual context covers Casual, Relaxing, Family Friendly, Cozy and Wholesome.
[Steam's tag guide](https://partner.steamgames.com/doc/store/tags) explains
why ordering matters. Tags can be inaccurate or ironic. We keep the review
totals and tag order for audit, and accept that conservative exclusions
can also remove plausible games.

The screening pass was performed by an assistant reading English descriptions,
without using a separate model service. It deliberately includes familiar
titles, different interaction loops, middle-volume releases and four smaller
games per group with fewer than 25 reviews. The first ten per group provide
a compact starting set. This is a purposive design sample. It provides no
human gold labels, popularity estimates or controlled comparison across genres.

[Assembly](../../scripts/studio/casual_catalog_release.py) prioritizes screened
rows, then tag rank in groups of four, then aggregate review volume and
ascending AppID. It deduplicates normalized series names across groups and
against earlier titles, including common numbered sequels, subtitle variants
and a limited set of recurring franchises. Series matching can miss renamed
sequels or conflate unrelated titles. The broader list is rule-filtered and
has no claim of individual review. Each group is capped at 1,244. No group
borrows titles from another to fill a quota.

## Reproduction

Run from the repository root in the project Python environment. The default
mode is offline. It checks each private snapshot before using it and fails
if pages are missing or if a prior screening decision no longer passes.

```sh
python -m scripts.studio.casual_discovery \
  --screened eval/v04/casual/screened.tsv \
  --output .cache/v04/casual-catalog/replay
pytest -q tests/studio/test_casual_discovery.py
```

A fresh reconstruction needs live queries and independent rescreening when
the catalog changes. Use a separate private cache and output directory.
With no screening ledger, this command produces discovery metadata only.

```sh
python -m scripts.studio.casual_discovery \
  --request-budget 50 \
  --cache .cache/v04/casual-catalog/fresh/pages \
  --output .cache/v04/casual-catalog/fresh/out
```

A budget-limited invocation stops at the limit. Repeating the same command
resumes saved pages. Keep a single writer and coordinate the daily allowance
with other Steam users of the same application. Each request is serial with
a minimum 2.1-second gap after the previous response. Redirects and API errors
stop the run. A 429 records a cooldown of at least 120 seconds and respects a
longer numeric retry interval. Source snapshots are private and excluded from
Git. A fresh live query cannot recreate earlier Steam rankings, review counts
or descriptions exactly.

Use Steam metadata within this application in accordance with the
[Steam Web API Terms of Use](https://steamcommunity.com/dev/apiterms).
FunAtlas is independent of Valve. Steam data is provided as available,
without warranty. The source code license does not grant ownership of Steam
data or game materials. No private user data is needed for this discovery pass.

## Frozen run on 2026-12-15

One tag response (version 711684454), 124 ranked query pages and 358
verification batches form the reproducible input. Separate exploratory probes
are outside those counts. The search yielded 31,858 distinct AppIDs before
filtering and queue limits. Of 12,525 independently verified IDs, 6,056 were
selected. The remaining 6,469 were excluded once each for eligibility rules
(2,960), the maximum group size (2,887), family duplication (517), English
description screening (91), display-title safety (12) and blocked tags (2).

| Group | Candidates | Early Access | 1–24 reviews | 25–249 | 250–2,499 | 2,500+ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Puzzle | 1,244 | 13 | 4 | 833 | 321 | 86 |
| Management | 1,244 | 219 | 500 | 375 | 282 | 87 |
| Idle | 1,244 | 102 | 250 | 632 | 305 | 57 |
| Arcade | 1,244 | 94 | 565 | 493 | 151 | 35 |
| Tabletop | 1,080 | 71 | 751 | 253 | 63 | 13 |

| Group | Screened | Early Access | 1–24 reviews | 25–249 | 250–2,499 | 2,500+ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Puzzle | 80 | 0 | 4 | 19 | 26 | 31 |
| Management | 80 | 6 | 4 | 23 | 27 | 26 |
| Idle | 80 | 3 | 4 | 20 | 27 | 29 |
| Arcade | 80 | 8 | 4 | 23 | 30 | 23 |
| Tabletop | 80 | 2 | 4 | 29 | 35 | 12 |

Tabletop had 1,080 qualifying rows under these rules and budgets. Its 751
low-volume candidates make coverage especially uneven. Those entries are
useful for discovery, but a positive review count alone offers no guarantee
of a design-relevant passage. New inventory and uneven localization create
further uncertainty. No category has been expanded with alternate labels
just to reach its cap.

Two local reconstructions produced byte-identical candidates. This snapshot
has zero repeated AppIDs, normalized series keys or description digests.
The 58 focused offline tests passed, including metadata identity, rate-limit
handling, stale judgments, blocked products, negative genre controls and
release invariants. They do not estimate precision for all unscreened titles.

| Artifact | SHA-256 |
| --- | --- |
| Ordered verification AppIDs, compact JSON array | `74bba38466bd76ff976293124aa851f289c1c1b2b9db9168a2e4fc2d073b195b` |
| candidates.jsonl | `0e52eef4abe4648b0b67a85375b8e4a2c9e7064d0f57b06dde98e078d810404c` |
| catalog.jsonl | `acaddc73bf22504cf027ef84654c0a2669e840acc047c2f8d96cacb9e94a1367` |
| screened.tsv | `98781844c93d32aa457dbe7b2b976b498eded0102288fb43d4c836006a3039f2` |
| facets.json | `7af536d186cd3fbf5ed61d97557aba1e05e9a7a7b2aa857353099ad119328a49` |

## Predeclared cross-genre assessment

Registered 2026-12-15 before seeing any proposed casual evidence. The
assistant has already screened the game descriptions and knows the titles.
It has not examined the selected player passages, announcements or proposed
annotations. This is an assistant assessment of a fixed candidate.

1. Before sampling, record the SHA-256 and count of the frozen preview and
   the digest of any supplied reservation list. Restrict to the 400 screened
   AppIDs above and their fixed primary genres. Exclude reserved keys,
   any keys previously used in an assessment and any explicitly supplied
   development keys. Report the counts removed.
2. Within each genre, target eight English Steam review observations,
   eight Simplified Chinese Steam review observations and four Steam
   announcement observations. Sort unique keys in each cell by ascending
   SHA-256 of UTF-8 `funatlas-v04-casual-validation-01/` concatenated with
   the key, then by key. Traverse the ranked list once selecting at most one
   key per AppID in that cell. If necessary, complete the cell from the
   remaining keys in rank order. Report repeated titles and any shortfall.
   Do not move seats between cells or replace unresolved cases.
3. For all selected cases, verify source and excerpt digests and record a
   passage-only assessment before revealing any proposed annotations.
   Apply the [same four scoring axes](community.md#scoring-before-release)
   as the deckbuilder validation. Preserve the assessed version and decisions,
   even if individual errors are subsequently withheld from a release.
   Report each genre separately. Twenty examples per genre cannot characterize
   its entire error rate, especially when multiple records share titles.
   No threshold, extraction rule or model is selected on this assessment.

## Cross-genre assessment results

On 2026-12-15 the frozen screened sample yielded **67 passes and 33 holds
in 100 checks** under the rule above. All 2,716 distinct candidate keys were
eligible. None overlapped the 332 prior key hashes. No additional reservations
or development exclusions were supplied. A second local implementation
confirmed the selections and ranks. All 100 source records and cited spans
matched their digests. The assistant wrote and sealed a passage-only note
for every item before seeing the proposed annotations. No seats were
reassigned, backfilled or replaced.

Each row below contains 20 checks. The eligible columns give the population
of observations in each genre and channel before sampling. Both means the
statement alone passed fidelity and design usefulness. Attachments includes
all applicable labels and fields.

| Genre | Eligible EN | Eligible ZH | Eligible updates | Games sampled | Faithful | Useful | Both | Attachments | All fields |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Puzzle | 335 | 243 | 38 | 19 | 16 | 17 | 13 | 19 | 12 |
| Management | 340 | 231 | 35 | 19 | 13 | 20 | 13 | 18 | 12 |
| Idle | 349 | 202 | 41 | 19 | 16 | 19 | 15 | 19 | 15 |
| Arcade | 333 | 140 | 19 | 18 | 18 | 18 | 16 | 18 | 14 |
| Tabletop | 275 | 108 | 27 | 19 | 16 | 19 | 15 | 19 | 14 |
| Total | 1,632 | 924 | 160 | 94 | 79 | 93 | 72 | 93 | 67 |

Each of the 15 cells had distinct sampled games. Before the cells filled,
the first pass over ranks skipped repeated AppIDs at English ranks 5
(puzzle), 4 (management), 5 (idle), 8 (tabletop) and Simplified Chinese
rank 3 (idle). Six games each appeared in two channels. These were
1040550, 334940 and 1128810 in both review languages, 1599600 and
3424610 in Chinese and updates, and 433950 in English and updates.

| Channel | Checked | Faithful | Useful | Both | Attachments | All fields |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| English reviews | 40 | 34 | 36 | 30 | 40 | 30 |
| Simplified Chinese reviews | 40 | 27 | 37 | 24 | 38 | 24 |
| Announcements | 20 | 18 | 20 | 18 | 15 | 13 |

The table below counts supported values among available fields. A dash means
the field was absent or inapplicable. Unassessed stance and omitted optional
fields are excluded. Component failures may overlap.

| Check | English | Simplified Chinese | Announcements | Overall |
| --- | ---: | ---: | ---: | ---: |
| Direct support | 39/40 | 39/40 | 20/20 | 98/100 |
| Scope | 38/40 | 34/40 | 19/20 | 91/100 |
| Subject | 38/40 | 37/40 | 20/20 | 95/100 |
| Nuance | 39/40 | 37/40 | 19/20 | 95/100 |
| Mechanic | 40/40 | 38/40 | — | 78/80 |
| Condition | 2/2 | — | — | 2/2 |
| Response | 4/4 | 3/3 | — | 7/7 |
| Stance | 26/26 | 25/25 | — | 51/51 |
| Record kind | 40/40 | 40/40 | 20/20 | 100/100 |
| Topic | 40/40 | 40/40 | 20/20 | 100/100 |
| Phase | — | — | 19/20 | 19/20 |
| Operator | — | — | 15/20 | 15/20 |
| Classification | 40/40 | 40/40 | 15/20 | 95/100 |

The most frequent fidelity problem was lost scope. Examples include
summarizing the cost of automating one ingredient without its unit and
turning a possible way to learn a game into the player's actual history.
Five otherwise faithful and useful update summaries failed because an added
capability had been tagged as a reward. Sparse optional fields limit how
much the apparent agreement on those fields tells us.

This exercise measures one assistant's assessment of a frozen candidate.
It cannot establish human agreement, the proportion of errors in all 6,056
games, a difference caused by review language, or any effect on player
enjoyment. Each genre receives equal weight, and the selected titles and
channel proportions differ from the underlying distribution. No model or
threshold was chosen on these observations.

### Rechecking the counts

The [decision ledger](../../eval/v04/field/casual-validation.tsv) retains
every hold. Run from the project root with standard Python to validate its
checksum, ordering, field applicability, derived decisions and counts.

```sh
python -I -S scripts/studio/community_validation.py eval/v04/field/casual-validation.tsv \
  --sha256 82aced4db801b8ec03d71285eb2a150837328b5b00bd3289d2d79da4b385c418
```

Private digests allow an authorized custodian to identify the exact
inputs. Reassessing the source text requires local access to those records.

| Frozen item | SHA-256 |
| --- | --- |
| Predeclared section above | `6bcebd6cc86a47d41ef27fe20c8e433151d40d9e03bc0ef3cf67d5c739cbc663` |
| Preview | `ec19e7dd0b76d2f5673548ddacb498a3e50860afa36ddede0ea2d5c6638bc6ba` |
| Prior exposure mask | `a8782351fea5b6b29755e4afcd7320d2ef1e7720bb936d84255c80c00c68098e` |
| Selection and proposed annotations | `0a3cc11d13ae55777db45ddfe53cf00938eba19f5918e33073413b0ec84f7862` |
| Passage-only input | `b916ded192b7a1b96e2d584c7024dea52910d86b5e0c21c47254477dbefa8490` |
| Passage-only judgments | `cec02a0340490be3cf4aafc9b76dc4d2c097ab20ae1a456fd9ecadb2c5b85465` |
