# Which games should get the next 1,600 review passages?

**Starting with the smallest coverage gaps brought 30 of 40 games to the target. Starting with the most reviewed games brought 13 of 40 there.** Popularity added more new game and topic pairs, 65 versus 56. The choice depends on whether a maker needs more games with several sources or broader topic coverage within games.

The [registered target](backfill-plan.md) requires **ten distinct Steam review documents covering at least three mechanic topics for one game**. We count documents by text digest and topics by their union. Multiple labels on one document still contribute only one document. These counts say little about the number of independent players, the accuracy of a reported rule or how much fun a game is.

## What each policy knew

The [original sample](../../eval/v04/field/by-game.tsv) included 80 games in each of five groups. Of those 400, 218 were released, had a clear gameplay loop in the listing assessment and fell below target. Only 127 had at least 40 eligible passages left in the saved Steam pages. We excluded edited reviews, prior attempts including rejections, duplicate texts and previously used spans. The [selector](../../scripts/studio/field/backfill.py) interleaved English and Simplified Chinese reviews by language and recommendation after ranking for relevance. It made no new Steam requests.

We [fixed the selections](../../eval/v04/backfill/selection.json) before extraction. Each policy chose eight games per group and 40 passages per game. Popularity used the catalog review count. The gap policy minimized `max(10 − documents, 3 − topics, 0)`, breaking ties by higher retained documents per earlier review passage. A stable hash resolved remaining ties. The gap group already had a median of seven documents per game, compared with four for popularity.

## What survived review

| Allocation | Passages | Proposed | Held | Retained | New game and topic pairs | At target before review | After review | Flash requests | Estimated CNY |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Popularity | 1,600 | 229 | 63 | 166 | 65 | 24 | 13 | 1,915 | 5.41 |
| Smallest gap | 1,600 | 241 | 72 | 169 | 56 | 34 | 30 | 1,833 | 4.84 |
| Unique work | 2,880 | 421 | 122 | 299 | 113 | 51 | 37 | 3,336 | 9.06 |

Eight games appeared in both allocations. Six reached the target. Each policy receives credit and cost for the shared games. The run processed them once. The two policies selected different mixes of games, so these totals describe this pool and objective.

| Group | Popularity reached target | Gap reached target | Shared games | Distinct games sampled | Reviews retained | Distinct games reaching target |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Puzzle | 4 | 7 | 4 | 12 | 49 | 8 |
| Management | 2 | 7 | 0 | 16 | 59 | 9 |
| Idle | 2 | 7 | 1 | 15 | 63 | 8 |
| Arcade | 3 | 6 | 2 | 14 | 66 | 8 |
| Tabletop | 2 | 3 | 1 | 15 | 62 | 4 |

After extraction, alignment, entailment, field and admission checks, 625 candidates reached individual model review. DeepSeek Flash passed 421. A separate coding assistant saw each source passage, title and proposal together with the policy hidden. It [withheld 122](../../eval/v04/backfill/review.tsv). For example, `m0005` omitted the restriction that a scoring effect applied only in certain worlds. This assessment used the [precision rubric](precision-plan.md). No human labels were collected.

The [optional update](../../eval/v04/backfill/update.json) adds English paraphrases of 204 English and 95 Simplified Chinese reviews. In 83 cases the local appraisal was disputed or unsupported and remains unassessed. Another 32 accounts recommended the game while criticizing a mechanic.

## Cost and verification

The [original field audit](../../eval/v04/field/audit.json) attributes CNY 40.41 exclusively to the 400-game depth sample, including announcements. This amount sits inside the CNY 367.43 field total. The [earlier ordering replay](expansion-plan.md) reused existing receipts. This study incurred a separate estimated CNY 9.06, including 34 truncated responses, below its CNY 15 ceiling. [Token estimates](costs.md) exclude editorial effort and hosting.

Run `uv run --offline --frozen python -m scripts.studio.field.backfill_audit` to reconstruct the [results](../../eval/v04/backfill/summary.json) from the [seal](../../eval/v04/backfill/seal.json), [request ledger](../../eval/v04/backfill/ledger.jsonl), [topic labels](../../eval/v04/backfill/topics.json) and recorded decisions. The [masking function](../../scripts/studio/field/backfill_run.py) maps proposal keys to review IDs. Checking the wording again requires the private source text.

The [index check](../../eval/v04/backfill/activation.json) found all 299 additions using their own statements within the known games and restored the base index. The [next round](depth-round.md) extends this optional edition.
