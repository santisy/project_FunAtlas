# Where the player’s observation went

**Keep the original passage locator. Try a second passage when the first one leaves an important condition unresolved. Treat the result as a candidate.** In a diagnostic of 150 games, looking elsewhere in the same games' existing reviews recovered observations missed in a prior reading. The combined search found a possible match in 35 of 150 games. Source checks supported at least part of the rule in 28. Just five matched the central action and its defining condition. BM25 alone was competitive. Nothing from this study entered the maker's search index, the earlier score tables or a new external model request.

Open **Trace a review** in the [offline reader](../viewer/README.md). Change the evidence standard and switch groups. The six [examples](../evidence/review-examples.json) connect the release, its original span and the follow-up reading without exporting review bodies.

## What could have been lost?

The title links below lead to the Wikipedia rules used as queries. The descriptions of player experiences come from our [review audit](../evidence/review-examples.json). They paraphrase separate Steam reviews.

* **The choice of passage.** For [Cook, Serve, Delicious!](https://en.wikipedia.org/w/index.php?oldid=1374742388) the published player summary covers long days and idle time. Elsewhere in the same review, the player describes cycling through two or three profitable dishes despite the incentive to vary the menu. A maker could replay the same demand and prices across menu rotations. No recaptured passage supplies sales telemetry. See reading 25, published key `g247020-recc5c0503317b0-4140df256c`, segment 4118.
* **The summary.** In [The Tiny Bang Story](https://en.wikipedia.org/w/index.php?oldid=1381635723), the summary calls out missed clicks. The same cited passage also mentions the effort required to find small objects in a small display area. A maker could separate time spent looking from aiming errors after locating the object. This account cannot identify the precise item needed to unlock a puzzle. See reading 34, `g96000-r9d09e5a86d730d-0c82e8ed93`.
* **The reader's interpretation.** In [Monster Train](https://en.wikipedia.org/w/index.php?oldid=1374650005), the summary already describes weakened enemies reaching a defense that can defeat the smaller ones. Both earlier readings marked a procedure. The new reading accepted the survival of the defense as a concrete consequence. This disagreement remains visible. See reading 67, `train-r4a12368462a920-3bdb4b94f1`. It cannot establish that the earlier reader was wrong.

The linked rules are FunAtlas adaptations of English Wikipedia contributors' descriptions, under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Individual receipts include credits and revisions. A player’s version may differ. All proposed checks are new hypotheses for a maker.

## Population and reading budget

This is a follow-up to the [summary census](../links/README.md). We already knew its results. Among 413 rules in 181 titles with both sources, 317 lacked a player statement marked as a specific experience on both readings and 96 had at least one. Within each group we used one rule per game in fixed salted order. We kept all 150 gap games and 72 earlier-match games, including 13 and two respectively with no eligible paired material. Forty-one games occur in both groups. Seventy of the 150 gaps concern puzzle games. The original 4,091 pair study remains separate.

The [plan](plan.md) and [source code](source.py) specify the population. The earlier statements refer to 1,663 reviews and 15 discussions. Discussions were outside this test. The added screen blocked 156 review excerpts. Another 336 had no eligible second passage. The 1,171 remaining reviews from 167 games each contribute their original cited passage. There are 731 marked English and 440 marked Simplified Chinese, with 10,074 and 4,423 alternative passages. A language label can be wrong. The screen is heuristic and conservative. It can block useful game terms such as staff and keys. The reader marked a further passage H. We do not publish raw reviews, author identifiers or Steam review URLs. Content hashes and offsets are locators, with no anonymity guarantee against someone who holds the text.

Alternatives are contiguous, disjoint from the published spans on that document and normalized against the inventory. They may overlap one another. The index uses the language of the review, with an English rule as the query. We did not search new source documents or the pool previously rejected before publication. No rejection rate can be inferred.

The first candidate is the original excerpt from the strongest eligible player summary under the previous frozen hybrid ranking. The second candidate depends on the method. All methods can read **at most two** passages. A hit requires either one to qualify. The same passage is judged once per rule and reading, whichever methods selected it. The new searches score more text than the second-excerpt baseline. Equal maximum reads do not imply equal compute, length or opportunity.

## Comparison before source inspection

| Add to the same first excerpt | Gap returns | Median characters | English hits / returned | Chinese hits / returned | Gap games matched / 150 | Earlier-match games / 72 |
|---|---:|---:|---:|---:|---:|---:|
| First excerpt alone | 137 | 228 | 10 / 100 | 9 / 37 | 19 | 45 |
| Next review's cited excerpt | 97 | 206 | 5 / 64 | 0 / 33 | 22 | 52 |
| Random in first review | 137 | 96 | 5 / 100 | 1 / 37 | 24 | 45 |
| Fusion in first review | 137 | 101 | 12 / 100 | 2 / 37 | 28 | 46 |
| BM25, all eligible reviews in game | 104 | 119 | 20 / 101 | 0 / 3 | 34 | 49 |
| E5, all eligible reviews in game | 137 | 118 | 15 / 116 | 3 / 21 | 32 | 47 |
| Fusion, all eligible reviews in game | 137 | 118 | 19 / 117 | 3 / 20 | 35 | 49 |

Return counts, lengths and language columns apply to the indicated passage alone in gap games. The two right columns include the fixed first excerpt. The [full table](../evidence/review-results.json) includes both groups, missing returns and the paired original for the fusion winner. The latter was used only for diagnosis. Median alternatives per eligible gap game were 23 across the game and nine in the first review. The first document offered two alternatives or more on 118 assignments. The random and ranked choices in that document coincided 36 times. The wider search stayed in the first review on 79 assignments. Lexical search often misses cross-language matches. The comparison does not justify universal use of any one method.

| Planned descriptive comparison on 150 gap games | Gained | Lost | Same | Change in pp | 95% by title, pp | Two-sided sign p | Holm p |
|---|---:|---:|---:|---:|---:|---:|---:|
| Ranked vs random within first review | 5 | 1 | 144 | +2.67 | 0 to +6.00 | .2188 | .2188 |
| All vs first review, both fusion | 8 | 1 | 141 | +4.67 | +1.33 to +8.67 | .0391 | .0781 |
| All by fusion vs next cited excerpt | 16 | 3 | 131 | +8.67 | +3.33 to +14.67 | .0044 | .0133 |

The last comparison includes 40 games with just one eligible review and 13 with none. Among the 97 with at least two, the count is 24 vs 16, with 11 gains and three losses, +8.25 points, interval +1.03 to +15.46, unadjusted sign p .0574. Percentile intervals and exact sign tests can disagree with few discordant observations. The other group has the reverse direction, 49 vs 52. No serving policy can select the group from prior answers on fresh questions. Evaluating a routing strategy would require a new test.

One Codex reader saw shuffled passages without ranking metadata or method identity. The [reading rules](plan.md) distinguish a reported experience (**A**, 167), the same action described without an experience (**R**, 89), a plausible but uncertain link (**Q**, 172), an unrelated passage (**N**, 617) and a withheld passage (**H**, 1). These counts total 1,046 first readings. All 167 A and 167 shuffled controls were read again in isolation. Prior labels were hidden. Similar wording and prior exposure may influence the same reader. This second selection cannot estimate general agreement or recover false negatives.

| First → second | A | R | Q | N | H |
|---|---:|---:|---:|---:|---:|
| A | 160 | 2 | 5 | 0 | 0 |
| R | 0 | 19 | 1 | 0 | 0 |
| Q | 0 | 0 | 32 | 0 | 0 |
| N | 0 | 0 | 3 | 112 | 0 |

## What survived a closer reading?

The [additional review](followup.md) followed the comparison. It retained the original two marks and examined all 160 A/A cells in 125 rule–review pairs. For 96 distinct rules, the original wiki excerpt supported 87, seven were withheld and two needed more context. Passage grades for the 60 gap cells were 10 on the central interaction with its defining constraint, 40 on one explicit part, nine weak, one held. The 100 earlier-match cells had 25, 71, four and zero respectively. A cell can fail several screens.

| Same maximum of two reads | Gap · any checked part | Gap · core | Earlier match · any checked part | Earlier match · core |
|---|---:|---:|---:|---:|
| First excerpt alone | 18 | 2 | 40 | 11 |
| Next review's cited excerpt | 19 | 3 | 47 | 17 |
| Random in first review | 22 | 2 | 40 | 11 |
| Fusion in first review | 25 | 5 | 41 | 11 |
| BM25 across the game | 29 | 6 | 43 | 13 |
| E5 across the game | 27 | 4 | 41 | 10 |
| Fusion across the game | 28 | 5 | 43 | 13 |

All four columns require support from the rule’s source passage and confirmation of the review detail. A core match can still leave unrelated clauses of a rule unanswered. These are retrospective sensitivity counts.

* Of 19 original matches in gap games, 12 had a relevant detail already in the summary, six had one missing from the summary and one was too weak. The changed judgments can reflect context, a more permissive reading of subactions or earlier mistakes.
* The wider fusion search found 22 matching alternatives in isolation. Six overlapped with the original first hit, leaving 16 additions. Four of the 22 concerned the core condition and ten concerned one part with a resolved detail. The detail in each of those 14 was absent from that review's excerpt and summary. Five were too weak, one had uncertain correspondence, one had a blocked rule and one an unclear rule. The 14 concern observations, including four in games already covered.
* Ten of the 16 additions survive the extra check. Only one of those ten addresses the core condition. Of the four core alternatives, three address rules already matched on the first reading. Two of those three add a core match where the first passage covered only one part. Across gap games this yields five core matches with fusion, compared with two for the original first excerpts.

None of these examples estimates broad knowledge coverage, the rate of harm caused by summarization or preference for a design.

## Reproduction

Run `python -m research.decision_evidence.replay` from the project root with Python 3.13 and NumPy. The [rank file](../evidence/review-ranks.json) provides document hashes, UTF-8 ranges, language labels and per-rule candidate orders. [schedule.py](schedule.py) reconstructs the 222 assignments. [tally.py](tally.py) binds both worksheets to the plan and reconciles all comparisons. [verify.py](verify.py) checks the follow-up against [per-passage dispositions](../evidence/review-scope.json). The [six illustrations](examples.py) include receipts for the four core alternatives and two controls. Raw text, the E5 vectors and private reading views cannot be reconstructed from those hashes. The source rebuild uses a private archive and a pinned E5 encoder. No raw archive is bundled.
