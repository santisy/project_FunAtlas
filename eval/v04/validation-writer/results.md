# Independent validation on twelve game-design questions

**Keep the candidate out of the serving path.** Its output limit left 11 of 24 opportunities unanswered. Median time including planning exceeded 17 seconds in both conditions. The original writer returned all 24 proposals but also made substantial design errors. The two independent assessments disagreed about which competing explanations counted, so neither writer showed a consistent advantage.

The [case sheet](cases.json) was written and sealed by a separate assistant without access to the earlier cases or results. The writer implementations had already been frozen. The [registration](registration.json) and [protocol](../../../docs/v04/validation-writer-plan.md) fixed the four conditions, original prompt checks, arm allocation, retries and rubric before any new generation. Both writers received the same author wording. Only the supplied evidence list differed between input conditions. No earlier draft was reused.

## Availability and assessment

Every case received a valid plan. The original returned all twelve proposals in both evidence conditions. The candidate returned six with records and seven without. Its other eleven requests hit 4,096 tokens, including six with records and five without. Nine returned no public text and two returned partial JSON. There were no schema retries. The earlier [exploratory repeat](../deliberate/results.md) lost 21 of 48 requests to the same limit. These are two separate studies on different cases.

Each of two assistant reviewers independently scored all 48 opportunities with the same four criteria. A complete pass requires a legal intervention, one specific adjustment, competing explanations of one voluntary decision and a variable common measure with a reversal condition. The first review is primary. The second measures robustness. Every missing proposal fails all four axes.

| Rater | Writer and records | Legal | Single | Decision | Metric | All four |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| First | Original, supplied | 5 | 12 | 10 | 10 | **3/12** |
| First | Candidate, supplied | 6 | 6 | 5 | 6 | **5/12** |
| First | Original, empty | 9 | 11 | 11 | 10 | **8/12** |
| First | Candidate, empty | 7 | 7 | 6 | 7 | **6/12** |
| Second | Original, supplied | 6 | 12 | 6 | 10 | **2/12** |
| Second | Candidate, supplied | 6 | 6 | 2 | 5 | **2/12** |
| Second | Original, empty | 9 | 11 | 5 | 9 | **3/12** |
| Second | Candidate, empty | 7 | 7 | 4 | 6 | **4/12** |

| Rater | Change | Gain | Loss | Both pass | Neither passes |
| --- | --- | ---: | ---: | ---: | ---: |
| First | New writer with records | 5 | 3 | 0 | 4 |
| First | New writer without records | 1 | 3 | 5 | 3 |
| First | Supply records to the original | 1 | 6 | 2 | 3 |
| First | Supply records to the candidate | 2 | 3 | 3 | 4 |
| Second | New writer with records | 2 | 2 | 0 | 8 |
| Second | New writer without records | 3 | 2 | 1 | 6 |
| Second | Supply records to the original | 2 | 3 | 0 | 7 |
| Second | Supply records to the candidate | 1 | 3 | 1 | 7 |

The reviewers agreed on 35 of 48 all-criteria verdicts. Agreement covered 47 legality, 48 single-change, 33 decision and 45 metric ratings out of 48 each.

The primary reviewer passed five candidate and three original proposals with records. Without records those totals were six and eight. The second reviewer found a tie with records and a one-case advantage for the candidate without them. Neither review saw an overall gain from adding records to either writer.

Agreement on the complete verdict includes eleven automatic failures. The reviewers agreed on 24 of the 37 delivered proposals. Most disagreement concerned which alternative explanation to accept. The first reviewer sometimes accepted another plausible explanation of the same decision. The second more often required the particular motive in the author's criterion. The criterion was hidden from the writers. This matters when the maker asked for rival predictions without naming a specific rival.

## Concrete cases

- **Shell lock, R05.** Both reviewers favored the candidate with records. The lock starts with 180 ms and four flashes of 150 ms each. Lengthening each flash to 210 ms respects the 30 ms grid and takes the total from 780 to 1,020 ms. The candidate counted immediate replays per lock opening. The original's 180 ms setting also fit, but its fallback proposed testing a cue outside the allowed change.
- **Drum badge, R03.** Both reviewers passed the original with records. It changed just the badge and compared voluntary Retune choices after the tutorial. The candidate with records reached the generation cap. Without records its competing prediction referred to a shuffle badge absent from both versions.
- **Rush order, R01.** The candidate correctly computed that the two parallel routes finish after nine and seven ticks. Packing takes two more. A rinse extends the finish to tick thirteen and a side job to fifteen. Both raters accepted the deadline calculation. They disagreed on whether a general dislike of rush jobs adequately tested the alternative of saving capacity for regular customers.
- **Survey dice, R02.** The original with records ruled out a threshold of eight because it thought success would become more likely than failure. In fact fifteen of 36 pairs succeed and 21 fail. Both reviewers accepted the candidate without records, which preserved the majority failure condition.

## Evidence use

The 120 supplied slots represented 116 distinct records from 110 games. There were 101 Steam review observations, twelve announcements, six store listings and one Wikipedia rule. All offers respected the selected genre. No discussion post appeared in these windows.

I inspected the public fields of all 37 returned proposals, including mechanism, contrast and experiment. I also compared each against the supplied game titles. I found no explicit external attribution or distinctive outside example in these fields. Observations supplied by the maker and proposed instructions to collect player reports were excluded. This check cannot detect unattributed influence.

Neither original condition cited a record. Two candidate proposals with records selected four valid Steam review keys. Both cases involved idle games. The reference questions are visible to a calling client but excluded from masked scoring.

| Panel and slot | Records selected | Transfer boundary |
| --- | --- | --- |
| R08 B | *Card Storm Idle* and *IDLE: Intergalactic Defense League Exterminators* | The questions ask about attention and retaining a perk in the maker's prototype. The original accounts describe a reset and the experience of preserving progress. |
| R04 D | *Idle Fields* and *Peckers* | Both questions explicitly name the outside title and carry a source claim into the question. This violates the instruction to ask only about the maker's game. |

For example, R04 D asked “Does the capped offline progress reported for Idle Fields transfer to this basket cap?” The cited account concerned an absence limit. One question confined to the prototype would be “Would keeping six pearls after waking the oyster change the decision compared with keeping two?” Both original questions passed the format and key checks. A valid key alone cannot ensure a good transfer question.

## Cost and time

| Writer and records | Requests | Input | Cached | Generated | Peak CNY | Off-peak CNY | Median seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Shared planner | 12 | 11,146 | 7,680 | 1,757 | 0.021295 | 0.010648 | 0.840 |
| Original, supplied | 12 | 28,158 | 8,704 | 4,279 | 0.073488 | 0.036744 | 2.575 |
| Candidate, supplied | 12 | 28,254 | 8,448 | 42,462 | 0.379646 | 0.189823 | 18.219 |
| Original, empty | 12 | 13,114 | 8,448 | 4,132 | 0.042726 | 0.021363 | 2.620 |
| Candidate, empty | 12 | 13,210 | 8,704 | 41,626 | 0.342368 | 0.171184 | 17.250 |

All provider calls consumed 93,882 input tokens and 94,256 generated tokens. The estimated incremental cost was **CNY 0.859523 peak or CNY 0.429762 off peak**. Total provider time was 438.003 seconds.

All 60 request digests and charges matched the local usage ledger. The eleven truncated calls alone accounted for 210.696 provider seconds and an estimated CNY 0.383485 at peak rates. All counts include failed and truncated requests. Median durations sum the public provider timing entries for planning and writing in each condition. The same planner is reused in each comparison and billed only once. The measurements exclude retrieval, validation, network time outside the provider client and interface overhead. Generated token counts follow the usage receipts. No private model reasoning is retained. Both cost columns are estimates from the repository's December 14, 2026 tariff.

## Reproduction and limits

The [sealed contexts](contexts.json) identify each candidate and offered record plus the exact initial and retry request hashes. Repeating the twelve searches reproduced the recorded candidate lists and writer inputs. The [public receipts](calls.json), [masked panels](panels.json), [assignment](assignment.json) and [sealed outcomes](sealed.json) support independent replay of the [computed report](report.json). The [primary](review-a.json) and [secondary](review-b.json) ratings retain the exact submitted bytes. The paired lists use zero-based case-sheet indices. The first command below uses the packaged evidence records. The second additionally reruns retrieval with the installed PostgreSQL vector index. Neither requests new model generations.

```sh
uv run --frozen python -m scripts.studio.validation_writer.run check
uv run --frozen python -m scripts.studio.validation_writer.run rerank
```

The twelve cases cover two requests in each genre. The deliberate selection of these cases limits any generalization to maker traffic. A different writer instruction, thinking mode, decoding setting and output limit were tested together. This study cannot isolate their individual effects. Wording or missing responses may expose a condition to reviewers. The review keys test written proposals. They do not establish that a generated game is enjoyable, that a cited analogy is valid or that a design change would succeed in a real playtest.
