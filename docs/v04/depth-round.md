# A second pass over unused Steam reviews

The [first update](backfill.md) increased the number of games meeting the coverage target from 18 to 55 in a 400-game sample. **The second update raised that count to 109.** A game needs ten distinct Steam review texts covering at least three mechanic topics. The target measures the supply of examples. It cannot establish independent player counts, reliable causal explanations or enjoyment.

## How the reading budget changed

The [second plan](depth-round-plan.md) used the first round's observed yield to allocate work. It supplies no independent estimate of the advantage of the gap policy. From the original 218 eligible titles, 93 remained below target with at least three retained documents and eight unused eligible passages. Of these, 32 also appeared in the first update. We excluded all previously attempted texts, including rejections.

For a game with `d` retained reviews, the [allocation](../../scripts/studio/field/depth_round.py) allowed `12 + 10 × max(1, 10 − d)` passages, capped at 80 and the remaining supply. The floor leaves room for games short on topics. Deduplication reduced the planned 4,586 passages to [4,585 sealed inputs](../../eval/v04/depth-round/selection.json) from existing pages. No game was substituted.

| Group | Games sampled | Passages | Proposed | Held | Retained | New game and topic pairs | Newly at target | Requests | Estimated CNY |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Puzzle | 13 | 577 | 64 | 16 | 48 | 22 | 3 | 592 | 1.59 |
| Management | 24 | 1,408 | 222 | 84 | 138 | 62 | 16 | 1,611 | 4.42 |
| Idle | 16 | 845 | 130 | 44 | 86 | 36 | 14 | 1,012 | 2.81 |
| Arcade | 24 | 1,105 | 155 | 34 | 121 | 39 | 16 | 1,168 | 3.01 |
| Tabletop | 16 | 650 | 69 | 24 | 45 | 15 | 5 | 577 | 1.29 |
| Total | 93 | 4,585 | 640 | 202 | 438 | 174 | 54 | 4,960 | 13.12 |

The same [screening process](../../scripts/studio/field/backfill_run.py) sent 943 candidates to individual model checks. A coding assistant assessed all 640 surviving proposals against their sources, without seeing progress toward the targets. The [review sheet](../../eval/v04/depth-round/review.tsv) records 202 holds. In `m0007`, a general time estimate became a claim that the reviewer had personally earned every achievement. Four games yielded no additions.

## What the two updates cover

Each group below contains 80 games. The counts combine the [baseline by game](../../eval/v04/field/by-game.tsv) with the [first](../../eval/v04/backfill/summary.json) and [second](../../eval/v04/depth-round/summary.json) sets of reviewed additions.

| Group | Base at target | After first | After both | Steam documents in base | Steam documents after both |
| --- | ---: | ---: | ---: | ---: | ---: |
| Puzzle | 5 | 13 | 16 | 385 | 482 |
| Management | 4 | 13 | 29 | 362 | 559 |
| Idle | 3 | 11 | 25 | 363 | 512 |
| Arcade | 4 | 12 | 28 | 347 | 534 |
| Tabletop | 2 | 6 | 11 | 280 | 387 |
| Total | 18 | 55 | 109 | 1,737 | 2,474 |

*Overboss* gained one document and reached ten across six topics. *Sleeping Valley* rose from ten documents to twelve and stayed at two topics. The selection favors games that already have evidence. All 133 distinct games sampled across both rounds had at least one review in the library before either pass.

The second round retained 339 English and 99 Simplified Chinese reviews. The local appraisal remains unassessed in 134. Across the whole optional edition, the 737 additions bring Steam review observations to 13,848. The 205 discussion notes, 973 developer changes, 481 Wikipedia rules and 7,300 catalog titles stay fixed.

## Verify the chain

The second [request ledger](../../eval/v04/depth-round/ledger.jsonl) includes 58 truncated replies. Estimated DeepSeek Flash charges were CNY 13.12 against a CNY 21 ceiling. Both updates together used 8,296 distinct recorded requests at an estimated CNY 22.18 beyond the original [fieldwork costs](costs.md). These estimates exclude calls without returned usage.

Run `uv run --offline --frozen python -m scripts.studio.field.depth_audit` to verify both updates and the saved [activation record](../../eval/v04/depth-round/activation.json). The [second update](../../eval/v04/depth-round/update.json) names the [first](../../eval/v04/backfill/update.json) as its parent. Both retain the original cutoff of December 15, 2026 at 00:00 UTC. Approval leaves the default edition and earlier trials unchanged.

The temporary index added 737 vectors. Searching each statement within its known game returned its record at worst second by keyword and first by vector. The transaction restored the base index. This checks indexing and rollback. A [separate search comparison](depth-search.md) tested whether differently worded questions could retrieve useful accounts from the additions.

Both updates expose English paraphrases, source metadata, document and byte-span hashes, and final request identifiers. The [seal](../../eval/v04/depth-round/seal.json) binds private proposals and review inputs by digest. Rechecking wording requires the original source text. The archive omits review bodies and player identities, and Steam edits or deletions can prevent a later match.
