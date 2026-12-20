# From a rule to an account of playing it

**140 reviewed rule–player pairs across 62 games.** Each pair links a rule summary to one player account. A rule or an account can appear in several pairs. Try **Casebook** and **Farm test** in the [offline reader](../viewer/README.md), or run the [lab profile](../lab/README.md) with `--linked`. Both sides of a connection carry their own date, source role, original byte range, digest and limitations. A player can disagree with a rule or have played another version. The descriptive link itself supplies no additional fact.

## A worked example

The [Rusty's Retirement rule](https://en.wikipedia.org/w/index.php?oldid=1378781535) covers issuing planting and clearing orders while workers manage the farm. The reader includes five reports about that interaction. One player in May 2024 found that leaving the game running after unlocking automatic sowing was enough to finish. Another in December 2025 enjoyed the shift to planning. A July 2024 account offered a testable condition, waiting for the whole field to empty. These three experiences could coexist. They supply no vote on which design will work for another game.

The fictional *Terrace Garden* exercise uses those reports to motivate a design question.

> “After I automate sowing, does the choice of planting plan still matter?”

In this hypothetical test, compare fields with zero, one and four standing crops when the worker arrives. Replacing the field immediately loses crops and leaves only one plan. Waiting for an empty field preserves the standing crop and leaves two plans on the declared examples. A [separate hypothetical comparison](../outcomes/README.md) checks whether the plans differ in cost or harvest under declared outcomes. A real project would still need to measure those outcomes. The [20-call record](../evidence/mcp-linked.json) includes four intentional refusals, a replacement, a disputed report, a rule withdrawal and an isolated second client. No person played this example.

Another connection concerns the [backpack selection rule](https://en.wikipedia.org/w/index.php?oldid=1381495372) in Backpack Battles. The rule summary mentions four classes. A player mentions six. Both describe choosing between two starting backpacks per class. That shared choice is the basis of the link. The material here cannot establish the class count in any target build. Both linked Wikipedia summaries above are adaptations by FunAtlas of English Wikipedia contributors' gameplay descriptions, under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). See the [notice](../../../docs/v04/wiki-notice.md).

## Where the 140 came from

The [plan](plan.md) and [admission criteria](admission.md) separate search, interpretation of summaries and the subsequent review of original passages. The starting edition has 184 titles with both roles. Three drop out after the research screen. In the remaining 181 games there are 413 rule summaries, 1,678 player statements and 4,091 possible same-title pairs. One person or one document can contribute multiple statements.

| Stage | Result | What was checked |
|---|---:|---|
| First reading | 4,091 cells | Every rule against every eligible player statement in the game. No retrieval ranking visible. |
| Second reading | 1,258 individual pairs | All marked cells plus 639 first-pass negatives in a different order. Same Codex reader. |
| Procedure or experience on both passes | 273 pairs | Includes descriptions, advice and requests alone. |
| Experience on both passes | 184 pairs | 96 rules and 177 player records from 72 titles. |
| Review distinct members | 273 statements | 249 supported, 17 uncertain, two materially changed and five screened out. |
| Both members supported | 160 pairs | Document digest, original byte interval and excerpt checked for each source. |
| Narrow overlap described | 140 pairs | The remaining 20 rely on uncertain scope or assumptions. [Reasons](operations.tsv) remain visible. |
| In the client | 80 rules and 135 accounts | 134 reviews and one forum post. Either source can be challenged. |

There are 66 connections in deckbuilding, 31 in puzzles, 12 each in management, idle and arcade, and seven in tabletop. Titles and interactions are unevenly represented. No cell measures prevalence, satisfaction or a causal effect. The same reader did the two masked passes and the later source review. It may have recognized some wording. The release itself has separate review decisions.

## Retrieval check before reading the pairs

For each query the search received the full text of a known rule summary. Candidates are restricted to the same game. Of the 336 rules with at least two options, only 90 have a strict match in this reading. All 336 count in each row. The last column conditions on those 90, which a live searcher cannot identify in advance. The rule order was recorded before reading the labels.

| Method | Match at rank 1 / 336 | Match in first three / 336 | Rank 1 match rate among 90 rules with a known match |
|---|---:|---:|---:|
| Fixed random order | 14 | 48 | 15.6% |
| BM25 | 53 | 75 | 58.9% |
| E5 query against passages | 45 | 67 | 50.0% |
| Equal reciprocal rank fusion | 53 | 71 | 58.9% |
| E5 passage against passage | 41 | 69 | 45.6% |

The exact random expectations are 16.75 and 42.31. BM25 gave no result on 56 rules. Fusion gained eight and lost eight first hits against BM25. No adjusted comparison improved on BM25. The [complete table](../evidence/links.json) also gives results over all 413 rules and for the broader definition. Conditioning on the 96 rules with a strict match across all games includes six single-option rules. Their only possible account can still be missed by lexical search.

The live casebook searches the smaller, already annotated collection. Its coverage cannot be estimated by testing against the same admissions. The [follow-up review](../review_context/README.md) asks whether the missing interaction ever appeared elsewhere in the original document. The [update study](../triads/README.md) checks whether three sources can establish the same action.

## Verification

Run `python -m research.decision_evidence.replay` at the package root. The [rankings](../evidence/link-grades.json), [commitments](../evidence/link-locks.json), both reading sheets, [support grades](support.tsv), [source and pairing dispositions](../evidence/link-review.json) and [final records](../evidence/connections.json) are sufficient to reconstruct the aggregate counts. Source text, its interpretation and independence of graders cannot be validated solely from hashes. The public material omits raw reviews and author handles.
