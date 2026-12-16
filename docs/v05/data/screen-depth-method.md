# How far does Steam review screening reach?

The [routing report](../../../research/data_recovery/screen_depth.py) counts distinct Steam review documents with one queued passage each. It keeps all 7,300 AppIDs in the [parent depth table](../passage-depth.tsv), including games with no queued documents or no priority results. A priority result asks for closer reading. It establishes neither a verified design observation nor a change to the released edition.

## Which documents count?

The [original inventory](../../../research/data_recovery/inventory.json) contains **252,836 documents from 6,407 games**. The three pools supply 52,945 from the [ranked draw](coverage-draw.md) (`fresh`), 12,688 previously unresolved reviews (`recover`) and 187,203 from the [extension](coverage-extension.md) (`extension`). These counts follow the queue checks and can differ from the raw draw sizes. The `older` pool adds documents from the [historical continuation](capture-depth-method.md) only after the inventory covers all 2,650 streams.

The totals include every inventory cohort. The JSON separates `candidate`, `development`, `confirmation` and `relabel` under `by_cohort`. The original inventory contains 360 development, 1,080 confirmation and 360 relabel controls. Only the development documents present in the queues count here. These masks describe the inventory at creation. Later trials can reuse material. No column measures extraction, readiness for release, independent authors or the prevalence of an experience.

## How to read the counts

For each game, `documents = scored + pending`. A document counts once across all pools. Repeated documents or passages stop the replay.

* **Scored** counts requests with an authenticated Decision receipt, including holds. `scored = priority + retain + defer + audit + hold`. `tokens` sums confirmed input tokens once per such request, including the question. Replayed receipts can predate the queue. For spending across jobs, retries and reservations, use the [expense verifier](operations.md).
* **Pending** combines `missing` (no request found), `outstanding` (open reservation) and `failed` (the last attempt ended in an HTTP error, an unsettled call or invalid usage). None contributes a route or confirmed tokens.
* **Unjoined** is the subset of scored documents whose verified result has yet to reach the inventory. A partial run derives their routes in memory. A disagreement with any stored result stops the replay.
* **Priority** means the [routing rule](../../../research/data_recovery/routing.py) returned `prioritize` at a usefulness score of at least 0.5. When noise is at least 0.55 and usefulness at most 0.06, a deterministic tenth of the request hash space goes to `audit` and the rest to `defer`. Other valid scores go to `retain`. A safety block or invalid answer with confirmed usage goes to `hold`. The [screen evaluation](decision-screen.md) explains the limits of this scheduling rule.
* **Language and vote** count English (`english`) and Simplified Chinese (`schinese`) documents, and the author's Steam vote on the whole game (`recommended` or `not_recommended`). The `priority_` versions restrict these counts to priority documents. The vote can differ from the sentiment of the passage.

The complete `screen-depth.tsv` has one row per AppID in numeric order. Join `app` to the [title lookup](../../v04/reviews.csv). Each row gives the discovery genre, retained Steam review count in the frozen parent (`parent_depth`), the counts above and each pool's document and priority counts.

The complete `screen-depth.json` summarizes all games, each genre, each pool, each pool within a genre and each parent depth band. The bands group games with zero, one, two to four, five to nine and at least ten parent documents. Each distribution gives a median, maximum and counts of games per range. **Zeros count toward every median.** A pool uses the full catalog as its denominator, or the full genre when grouped by genre. Games can occur in multiple pools. Their title counts cannot be added.

* `priority_parent_below_1` and `priority_parent_below_10` count games with at least one priority document and, respectively, zero or fewer than ten parent reviews. The corresponding `parent_below_*_games` counts supply denominators. `ten_priority_games` counts games with at least ten priority documents in the given group.
* `older_first_priority_games` counts games with priority documents only in the older pool. Two subtotals apply the same parent depth cutoffs. `older_new_games_with_priority` further requires that the game had **no documents at all** in the original inventory. The parent's retained count stays unchanged.

## Offline replay

Run from the repository root with the private queues, control masks, indexed inventories and local Decision ledger available. No command contacts a provider, performs an inventory join or creates a queue.

```sh
.venv/bin/python -B -m research.data_recovery.screen_depth --partial
.venv/bin/python -B -m research.data_recovery.screen_depth --write
.venv/bin/python -B -m research.data_recovery.screen_depth --verify
.venv/bin/python -B -m pytest -q tests/studio/test_screen_depth.py
```

`--partial` prints one JSON object with totals and writes no report. It includes the original inventory and any available complete older inventory. Check `includes_older` before comparing runs. Each indexed query finishes before the program processes the next batch of up to 1,024 documents. During live screening, different batches can reflect different moments. Rerun after the jobs finish for settled counts.

`--write` and `--verify` require both complete inventories, zero pending requests and zero unjoined receipts. Writing creates only missing files under `docs/v05/data/`. Existing files must match byte for byte. Verification rebuilds both reports in memory and compares their bytes. With no flag, the same complete replay prints totals without writing.

The [inventory reader](../../../research/data_recovery/inventory.py) checks manifest seals. The report verifies frozen queue and policy hashes, reconstructs each input and [screen request](../../../scripts/studio/field/decision_screen.py), checks its AppID, genre, depth and study mask, and reads matching attempts from the [private ledger](../../../scripts/studio/field/decision_ledger.py). It checks retry order, status, receipt checksum and usage, then recomputes the route and compares all joined fields. Both databases open read-only. Public output contains only catalog identifiers, counts, summary statistics and aggregate hashes. The `screen_receipts_sha256` hash covers consecutive pairs of binary request and receipt digests in `fresh`, `recover`, `extension`, `older` order and ascending ordinal within each pool. It detects a changed receipt even if routing totals stay the same.
