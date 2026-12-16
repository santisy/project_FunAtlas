# Public project discussions for five casual game groups

## Sampling plan frozen on 2026-12-15 at 15:59 UTC

The target is 6,056 additional Steam AppIDs. The [catalog](../../eval/v04/casual/candidates.jsonl) and the 400-title [depth sample](../../eval/v04/casual/catalog.jsonl) are frozen before discovery. The depth sample is used to report coverage only. Each game belongs to one Steam group, even when itch.io tags overlap. Previous discussion inputs are read only to exclude duplicates. Only posts dated before 2026-12-15 UTC are eligible.

Read up to 20 public browse pages per section, beginning at `https://itch.io/games/` with the listed path. The five groups receive the same maximum number of listing pages. Stop a section at a failed or redirected browse page. Do not substitute a different section when the sample is sparse.

| Group | Fixed sections |
| --- | --- |
| Puzzle | `genre-puzzle`, `top-rated/genre-puzzle`, `tag-sokoban`, `tag-match-3`, `tag-logic` |
| Management | `tag-management`, `top-rated/tag-management`, `tag-tycoon`, `tag-resource-management`, `tag-time-management` |
| Idle | `tag-idle`, `top-rated/tag-idle`, `tag-clicker`, `top-rated/tag-clicker`, `tag-incremental` |
| Arcade | `tag-arcade`, `top-rated/tag-arcade`, `genre-rhythm`, `tag-bullet-hell`, `tag-pinball` |
| Tabletop | `tag-board-game`, `top-rated/tag-board-game`, `tag-dice`, `genre-card-game`, `tag-solitaire` |

Use the full Steam title map to discover candidate projects. A browse title must match one catalog title after conservative normalization and removal of an explicit demo or prototype marker. Reject ambiguous matches. Confirm a single matching Steam AppID in the project's own description, then check the project heading or exact path. A Steam link posted by a commenter does not qualify. Select at most 400 candidate projects, interleaving Steam groups in stable hash order and preferring different AppIDs before duplicate project listings. Finish first pages before requesting older comments. Follow only the project's own numbered pagination links, for up to five discussion pages per confirmed project including the initial page.

The total network allowance is 1,500 requests, including robots and policy checks. Reserve ten requests for the initial access review. Use one sequential client, wait at least five seconds after each response and honor longer advertised delays. Do not follow redirects, query search, visit profiles, sign in, fetch media or contact authors. Stop on rate limiting or access refusal. A partial capture remains a partial sample.

The [terms of service](https://itch.io/docs/legal/terms) restrict collection of information about people. The [community rules](https://itch.io/docs/general/community-rules) address personal information. The [site's robots file](https://itch.io/robots.txt) and each project origin's own rules govern the requests. Public visibility does not grant a general redistribution license. Keep filtered gameplay passages private. Retain no comment-author fields, profiles, votes or raw page HTML. Screen before writing any post text. Report only aggregate statistics and checksums here.

Apply the existing language, privacy, game-mechanic, context, duplicate and thread filters. Exclude repeated locators or normalized text relative to the earlier discussion sample. Label demo and prototype discussions explicitly. The remaining project builds are unverified. A qualifying comment is an input for review. It cannot establish a shipping rule, player prevalence or causation.

The ordered section list and per-section limits were fixed before the first listing request. The SHA-256 of the encoded section list is `df98bf3e76de1d3545b6e1e148ccc02d3dd8f9fc3d2df8c588f526922ee2e59d`. The initial policy check pinned normalized sections 3–5 of the terms at `b68c4787fc9c6ea9afa0d008220827e293173b08345bf26e758a0c47f1090586`.

## Verification and replay

The UTF-8 plan above, through its final newline, has SHA-256 `1ff31a8c0468bcb0b8a44cf62297c13600d9b10787754ce5d455673d84769850`. The [capture code](../../scripts/studio/casual_forum.py) checks both catalog snapshots against fixed hashes. The 400-title subset contains 80 games in each group. The full catalog has no duplicate normalized title keys. The title filter rules out 23 catalog keys shorter than four characters. Heading checks use the visible project title when available. An image-only heading requires a matching project path. The parser rejects shared prefixes, other editions and ambiguous publisher links.

Use the local checks without accessing the network.

```sh
pytest -q tests/studio/test_community.py tests/studio/test_casual_forum.py
```

Operators with private captures can replay them with `python -m scripts.studio.casual_forum`. The command checks cached page digests, reads the earlier discussion file solely for duplicate checks, and writes private `inputs.jsonl` and `summary.json` under `.cache/v04/casual-forum/`. Missing pages stay missing. A new network capture needs an explicit `--live` and a fresh access review. The acquisition ledger caps all attempts at 1,490 across launches, including checks on each origin. A lower `--limit` applies to the current run. Access refusals persist as a stop marker. Changed terms require another review.

Only a project page with one matching Steam AppID can introduce older pages. The next URL must be a link from that same project with a numeric cursor. Posts retain the initial project's build caveat throughout pagination. A preview marker in the listing, path, heading or publisher description triggers `demo_or_prototype`. The label `unverified` means the exact build is unknown. A player may have played a different revision in either case.

The initial screen rejects posts with recognized disclosures, contact links, block quotations, identifiable publisher replies and other noise. Language checks combine the original English vocabulary filter and an ASCII share of at least 90% of letters. This heuristic can miss multilingual passages or exclude English text containing many accented names. Post dates use the displayed calendar date. Edited or removed content before capture cannot be reconstructed. Conflicting repeated observations are excluded. If one version of a post fails the privacy screen, another eligible version with the same identifier cannot enter the output. The output check requires a confirmed title, a dated itch.io post, a valid build caveat, a unique locator and normalized text, and at most two posts per thread across both samples.

During collection, an independent check of the first 156 provisional passages flagged one mention of a social platform outside the inherited list. At 16:56 UTC an offline exclusion added further platform names and possible personal disclosures. The `additional_privacy` count reports those exclusions. The change could only remove rows. It altered no network route, title decision, sampling quota or source cutoff. A separate reporting fix distinguishes failed heading checks from successful heading matches.

The summary separates matched project links, confirmed Steam titles, raw comment blocks, screened passages and deduplicated inputs. Group counts follow the exclusive Steam catalog assignment. A browse tag can produce candidates in any group. Tag order, visibility, comment volume and a finite page budget all influence coverage. These counts measure discovery and filtering. Independent semantic review is required before any passage can support a design consultation.

## Capture results on 2026-12-15

The [aggregate record](../../eval/v04/casual/forum-summary.json) reports **1,527 screened inputs from 1,419 threads and 110 distinct games**. Of these games, 17 are in the separate 400-title depth sample. The remaining 93 come from the broader catalog. The posts span 2015-12-26 through 2026-12-08. The private input file has SHA-256 `33c0d1568296905d4e97bb5d1e7bbf845d089bc7f28d308606b4cbfe6e30b968`.

| Steam group | Catalog games | Projects visited | Confirmed titles | Titles with inputs | Of those, in depth sample | Inputs | Preview flag |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Puzzle | 1,244 | 106 | 29 | 14 | 3 | 207 | 28 |
| Management | 1,244 | 47 | 12 | 5 | 1 | 40 | 0 |
| Idle | 1,244 | 157 | 94 | 80 | 11 | 1,173 | 662 |
| Arcade | 1,244 | 42 | 11 | 10 | 2 | 105 | 85 |
| Tabletop | 1,080 | 48 | 3 | 1 | 0 | 2 | 2 |
| **All** | **6,056** | **400** | **149** | **110** | **17** | **1,527** | **777** |

Idle accounts for 76.8% of inputs. Ten titles account for 38.6%, while 13 titles have only one input each. Tabletop has two passages from one game. Those passages cannot establish a pattern across tabletop titles. Report title coverage alongside passage counts. The build heuristic marked 50.9% of passages as possible demos or prototypes. Broad markers such as “classic” can also occur in a title. The other 750 passages have unverified builds. None can independently establish the current Steam version.

### Access and matching

Discovery ran from 16:03 to 17:58 UTC. Seven preliminary policy and directory checks plus 1,301 acquisition attempts stayed within the 1,500 allowance. Acquisition used 365 robots checks, one terms check, 462 listing requests, 400 project pages and 73 older discussion pages. Two fixed sections, `genre-rhythm` and `genre-card-game`, returned HTTP 404 on their first page. Both sections ended there. This left 460 usable listings. There were no access refusals or page-cache misses during final replay.

The listing filter produced 440 project URLs for 419 possible AppIDs. The fixed ordering selected 400 distinct titles. Of those, 226 lacked a single matching Steam link and 25 failed the heading or fallback check. All 149 accepted projects had matching headings. A separate identity check flagged three short title keys, 13 differing project paths and two titles with non-ASCII letters. Review of these 18 cases confirmed agreement between the Steam title key, listing, heading and publisher link. No case relied on a project path alone.

### Filtering and checks

The parser observed 8,792 comment blocks on confirmed pages. Of those, 6,426 reached text screening. The screen excluded 2,362 by length, 1,727 for limited gameplay context, 588 for privacy or noise and 197 for language. Of the 1,552 remaining, the two-per-thread cap excluded 23 and the additional privacy check excluded two. Replaying first pages alone returned 825 inputs. Older pages increased the count by 702.

Two offline replays produced byte-identical private inputs and summaries. A separate pass traced every retained identifier and normalized passage through its cached page and pagination chain to one confirmed Steam project. No AppID, post locator or normalized passage overlaps the original 1,213 discussion inputs. The earlier input file retained its original checksum. The [new synthetic tests](../../tests/studio/test_casual_forum.py) and existing community suite passed 62 checks, including robots refusals, changed terms, redirect handling, ambiguous titles, unsafe edits, page integrity and offline replay.

No model generated or rated these inputs during capture. The local checks cover format, source matching, filtering and duplication. They cannot establish that each writer played the game or that a reported reaction applies to other players.
