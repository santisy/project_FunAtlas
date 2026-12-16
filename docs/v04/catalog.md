# How much does a Steam label tell us?

A designer wants to know when to offer a card removal option during a run. Steam's Roguelike Deckbuilder label gives 1,244 places to look. How much of that list actually describes changing a deck during play?

A separate assistant read 60 sampled listings. It found that **21 explained both parts of the loop**, 37 described a related or incomplete mechanism, one was unclear and one no longer matched its captured description. For example, the [Dungeons & Degenerate Gamblers listing](https://store.steampowered.com/app/2400510/) describes buying and removing cards through a sequence of challenges. [Pawnbarian](https://store.steampowered.com/app/1142080/) illustrates a useful disagreement. Flash accepted the description of upgrading cards. The independent assessment wanted to see a change to which cards were in the deck. Both observations concern what the captured store pages say. Other sources may supply the missing rules.

The [registered criteria](catalog-plan.md) apply to each game's full English description under the same normalization as the catalog. A short description can stand in when no full description was provided. Some responses in the English locale contain another language. A positive decision needs two different source phrases with verified byte positions. The classifier does not see the review count, other evidence or ranking. Teams looking for adjacent mechanisms can keep partial examples. A narrow question about a specific rule still calls for source inspection.

## Selection trade-offs

Consider the 59 assessable deckbuilder descriptions. The reference is an independent reading by a coding assistant. No human labels were collected.

| Candidate screen | Sent to designer | Also clear to assessor | Missed assessor positives | Binary agreement |
| --- | ---: | ---: | ---: | ---: |
| Take every discovery result | 59 | 21 | 0 | 21/59 |
| Also require a [card tag](../../src/funatlas/studio/catalog.py) | 46 | 17 | 4 | 26/59 |
| Check the described loop with Flash | 27 | 17 | 4 | 45/59 |

The last two methods found the same number of positives. They can miss different titles. Ten of the model's 27 positives still had an unresolved condition in the independent assessment. We keep this field as a discovery aid in [by-game.tsv](../../eval/v04/field/by-game.tsv). It has no effect on admission, retrieval results or title counts. Never use it alone to remove games from the corpus.

## All six groups

The [listing ledger](../../eval/v04/casual/loops.jsonl) covers every AppID. Its two locator fields are a digest of the normalized listing and an array of half-open UTF-8 byte spans with their own digests. Join by `app`. The two phrases for a clear decision correspond to the two elements in the [rubric](catalog-plan.md). A partial result has one phrase. Other statuses have none. The system deliberately retained no free-form explanation from the model.

| Discovery group | Catalog | Clear | Partial | Unclear | No classification |
| --- | ---: | ---: | ---: | ---: | ---: |
| Roguelike deckbuilding | 1,244 | 570 | 458 | 185 | 31 |
| Puzzles and matching | 1,244 | 491 | 535 | 204 | 14 |
| Casual management | 1,244 | 760 | 393 | 61 | 30 |
| Idle and incremental | 1,244 | 633 | 484 | 115 | 12 |
| Arcade and reaction | 1,244 | 740 | 407 | 74 | 23 |
| Cards, dice and board games | 1,080 | 520 | 394 | 149 | 17 |
| Total | 7,300 | 3,714 | 2,671 | 788 | 127 |

Of the 127 abstentions, three current descriptions failed to match their digest, four matched empty descriptions and six exceeded 9,000 characters. Of 7,287 calls, 93 returned a phrase that could not be bound under the protocol and 21 returned an invalid structure. The [receipts](../../eval/v04/casual/loop-receipts.jsonl) imply CNY 3.58 at the [off-peak tariff](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/) used in this run. This covers only description checks.

The [160 independent decisions](../../eval/v04/casual/loop-validation.tsv) cover the 60 deckbuilders and ten games from each of the two sampling strata of each additional genre. No missing descriptions were replaced. `Clear` counts as positive. For the binary screen, an unmatched phrase or invalid output abstains and sends no result. For exact agreement either counts as a miss. The [full confusion matrices](../../eval/v04/casual/loop-audit.json) include the depth and light subgroups.

| Group | Assessed | Assessor clear | Flash clear | Both clear | Binary agreement | Exact agreement |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Deckbuilder | 59 | 21 | 27 | 17 | 45 | 35 |
| Puzzle | 20 | 13 | 10 | 10 | 17 | 14 |
| Management | 20 | 18 | 10 | 10 | 12 | 11 |
| Idle | 20 | 14 | 12 | 10 | 14 | 14 |
| Arcade | 20 | 14 | 12 | 11 | 16 | 14 |
| Tabletop | 20 | 13 | 15 | 12 | 16 | 15 |

Management exposes the downside of a strict screen. The model selected ten cases and the assessor agreed on all ten. It also missed eight cases that the assessor would have sent to the designer. Pooled counts, 120/159 binary agreement and 103/159 exact agreement, describe this sample alone. Selection probabilities differ across strata, the criteria vary by group and neither reader played these games for this check.

## Reproduce or check the study

The following public verification needs the source checkout and Python dependencies. It checks input coverage, receipt references, span bounds, selection, policy hashes and every count. It needs no database or API key.

```sh
uv run --offline --frozen python -m scripts.studio.field.loop_audit
```

Rebinding phrases to source words requires private snapshots. For an independent attempt in a separate directory, the first command makes at most 210 batched Steam requests. It may return different results as store pages change. The second command permits transmission of the normalized public listing text to Flash and incurs costs. Without `--live`, only identical receipts can be replayed. Keep the temporary directory private. These commands cannot overwrite the published assessment.

```sh
work=$(mktemp -d)
uv run --frozen python -m scripts.studio.field.loop_sources \
  --fetch "$work/pages" --requests 210 --sample "$work/blind.jsonl"
uv run --frozen python -m scripts.studio.field.loop_check \
  --pages "$work/pages" --out "$work/checks" --live
```

The local daily spending limit covers every process using that meter. A full pass can exceed the default. See [cost accounting](costs.md) before a paid run. The original run reused the private casual discovery pages and rechecked the deckbuilder cohort in 36 requests.

## Audit amendments

Two recording errors were corrected. The independent ledger originally contained a literal formatting prefix in 157 rationale fields. Only this prefix was removed. The initial file digest was `192ebba5daddc2d3d09a022714328378dc68ee0e803b641444c924df3c8dfc59`. Every decision and its position remained unchanged.

The initial [source reader](../../scripts/studio/field/loop_sources.py) with digest `424e2b3e3688c0652662c9730fbd4e364f87f46c7c1ee8bf1680cbae6e958b31` allowed a later search summary to override an already matched long description. The initial ledger digest was `df00a7c21bf6a865c88bfdef15848e4642596a0f6e4416a4f6d84249539b9797`. Replaying it offline changed only the reason from changed to oversize for AppIDs 573060, 1679680, 4158040, 4946460 and 5582710. The blind sample, 7,287 request and response receipts and all assessment matrices were identical. The [regression case](../../tests/studio/test_v4_loop_audit.py) covers both page orders.
