# What makes a design observation usable?

A valid passage hash resolves a piece of text. A designer still needs to know who did what, under which conditions, in which build, and how far the claim can travel. A model can find the correct passage and still mistake a proposed feature for a shipped one. It can also describe an event faithfully and attach a misleading interaction label. We measured both kinds of failure.

The intended use is design investigation. A useful observation helps a maker identify an action to try, a constraint to preserve, a point of uncertainty or an observable consequence. A mechanism that a reviewer disliked in one game can be essential to a different game. Keep the original account and the proposed transfer separate.

## What the checks measure

| Question | Example of a failure | Consequence |
| --- | --- | --- |
| Does the citation resolve? | A news item's byte range belongs to another paragraph. | Do not use the statement. Preserve the retrieval failure. |
| Is the statement faithful? | The player wanted an undo button. The annotation says they pressed one. | Hold the observation. A wish does not establish a rule. |
| Is it actionable? | A review says only that there was a lot to do. | Keep it out of the design sample. |
| Are the fields supported? | The review describes the shop. A tag says the failure happened during the draw. | Hold it or omit an unsupported optional annotation during construction. |
| Is transfer plausible? | A designer applies a complaint about a paid reroll to a free preview. | Name the missing cost, explain the limit and look for a closer comparison. |
| Did a change make a game more enjoyable? | A test bot finished sooner. | Seek player judgments under a controlled comparison. |

The first four rows are data questions. The last two require a separate [consultation exercise](engine.md) and [playtest study](trials.md). The [collection procedure](collection.md) links every stage to its implementation.

## Which policies were tried?

The model was DeepSeek Flash with a fixed deployment fingerprint. The assistant that read the samples worked separately from that provider. It read the source windows before seeing the proposed labels. These are assistant judgments. There were no independent human labels. The repeated readings share a rubric and may share blind spots.

### Early checks

The [first diagnostic](../../eval/v04/field/steam-spot.tsv) had 18 passing and 18 held observations. We tried [nine prompt, reasoning and batch configurations](../../eval/v04/field/gate-study.json). A direct check with reasoning disabled retained all 18 passing items and 17 of the 18 failures. The compact three-item check retained 16 passing items and six failures. It generated 21,386 tokens across 12 requests, compared with 211 for the direct six-item check. It was markedly more expensive. A setting with more reasoning also lost several batches to truncation.

The [next 72 records](../../eval/v04/field/confirmation.tsv) exposed a different problem. Only 39 passed all requirements. The [diagnosis](../../eval/v04/field/diagnosis.tsv) identified 65 faithful statements, of which 56 were useful. A check confined to the prose would miss problems in the structured fields. These 72 cases subsequently became development material.

We ran [14 variants](../../eval/v04/field/refinement-study.json) covering source-only classification, direct editing and anchored field extraction with different schemas and batch sizes. One direct editing variant marked 69 of 72 clean. The six-item anchor method instead returned 41 supported sets of fields, 28 without a supported appraisal and three without a supported lever. These quantities concern different tasks. A missing appraisal can leave a useful action. We retained a source-only classification followed by an explicit field check. Disagreement on the topic, phase or operator can exclude a candidate. Optional reactions and conditions require independent support. A direct reversal of positive and negative sentiment excludes the item.

In a [fresh 96-item check](../../eval/v04/field/validation.tsv), every span resolved, 79 statements were faithful, 69 were also useful and 56 passed all fields. That distinction motivated a further [admission experiment](admission.md).

### Admission and independent checks

We compared six single checks and all 15 two-check intersections on the earlier development items. The [scoring table](../../eval/v04/field/admission-study.json) uses the registered retention floor and penalty for an unfit statement. The selected pair, `direct4` with `fields4`, retained 48 of 72. Of those, 40 were faithful and useful and 30 passed every field. The direct check alone retained 56, including 34 that passed every field. The extra check reduced the unfit statements from eleven to eight and lost four good items.

Next came two new source-first assessments. The [deckbuilder check](../../eval/v04/field/admission-validation.tsv) retained 62 of 96 and the [five-group check](../../eval/v04/field/casual-validation.tsv) retained 67 of 100 under the full rubric. All known failures were excluded. Different cohorts and sampling frames prevent interpreting these counts as a matched change from 56 of 96.

### Final model check

The [precision plan](precision-plan.md) fixed the score, retention floor and cost ceiling before drawing 120 new calibration cases. We tried a direct search for counterevidence, an independent reconstruction followed by comparison, and an individual reasoning check. Their intersections use the same recorded responses. The [calibration assessment](precision-audits.md) approved 86 cases before any additional model filtering.

| Checks after admission | Retained | Passing among retained | Good items lost | F0.5 | Off-peak CNY per 1,000 inputs |
| --- | ---: | ---: | ---: | ---: | ---: |
| None | 120 | 86 | 0 | 0.760 | 0.00 |
| Countercheck | 116 | 84 | 2 | 0.764 | 0.45 |
| Reconstruction | 89 | 67 | 19 | 0.758 | 0.88 |
| Individual reasoning | 84 | 66 | 20 | 0.782 | 3.10 |
| Countercheck and reasoning | 81 | 64 | 22 | 0.780 | 3.55 |
| Countercheck and reconstruction | 87 | 66 | 20 | 0.760 | 1.33 |
| Reasoning and reconstruction | 66 | 52 | 34 | 0.743 | 3.97 |
| All three | 64 | 51 | 35 | 0.746 | 4.43 |

The [full-precision scores](../../eval/v04/field/precision-study.json) chose individual reasoning. Of the 84 retained observations, 66 passed. Twelve others had problems with fidelity or utility and six had attachment errors alone. Excluding known errors after assessment cannot raise the reported test score. The observed cost is incremental for this check. Earlier stages, experimentation, retries and engineering probes have separate costs.

**Sensitivity check.** After selecting the policy we removed each of the 108 calibration titles in turn, including every observation about that game. The [offline calculation](../../scripts/studio/field/qualified.py) reruns the original scoring code, including eligibility and costs, using the remaining judgments and receipts. Individual reasoning ranked first in 106 runs. Countercheck plus reasoning ranked first in two. The selected policy's F0.5 margin over its best alternative ranged from -0.00302 to +0.00899. This is an exploratory stability check on the same labels. It supplies no new source judgments. The policy remained fixed for the independent test.

### What survived on unseen material?

The [source-first review](precision-audits.md) covered 180 new records across 177 titles. The assistant read and recorded judgments about the source passages before seeing the proposed English annotations. All 180 passages resolved. **132 passed the full rubric**. Of the 48 held, 21 had a fidelity issue, 16 more lacked specific design information and 11 more had an unsupported attached field. Storing the text and its classification together makes the last failure visible.

The assistant passed 47 of 68 English review windows, 53 of 68 Simplified Chinese windows, 28 of 36 changes and four of eight discussion posts. Steam language labels identify sampling buckets and can disagree with the text. The quotas give each discovery group 30 cases. These proportions do not estimate corpus-wide precision. The release removed all 48 known failures and another 64 records held in a [separate discussion review](discussion-review.md). The reported denominator stays 180.

To inspect a specific citation, read its statement, limit, source date and screening history. If the advice hinges on a numeral, duration, player intention or newly released rule, follow the source locator and check the claim. When the source no longer resolves, label the unsupported assumption and test it in the target build.

### Would the same call admit the same observation?

A saved receipt will replay exactly. To test a fresh request we [registered two more rounds](repeatability-plan.md) on the same 120 cases. Every input digest matched the original. The model, deployment fingerprint and settings stayed fixed. The two new rounds cost an estimated CNY 0.737 together.

| Decision rule | Kept | Passed assessment | Errors retained | Good items lost | Precision |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original | 84 | 66 | 18 | 20 | 78.6% |
| First repeat | 82 | 65 | 17 | 21 | 79.3% |
| Second repeat | 89 | 70 | 19 | 16 | 78.7% |
| At least two passes | 86 | 67 | 19 | 19 | 77.9% |
| Three passes | 72 | 58 | 14 | 28 | 80.6% |

The three runs had similar precision but disagreed on **25 of 120** admission decisions. Of the 115 cases with three complete replies, 23 had a split decision. Incomplete replies counted as holds. In the [recorded results](../../eval/v04/field/repeatability.json) 23 cases passed zero times, 11 passed once, 14 passed twice and 72 passed every time.

Relative to the original, the first repeat dropped ten cases and added eight. The second dropped four and added nine. Between the two repeats, six dropped out and thirteen entered. Requiring unanimous approval removed four errors at the cost of eight more usable records. Fourteen errors survived every round. A maker who plans to act on a single example should still check its source. We kept the original policy for the independent test. These repeated assessments use the same calibration labels and cannot provide a fresh estimate of accuracy.

## Can a maker read two phrases in isolation?

One account describes optimizing building placement **to meet** an income target. A shorter phrase can make it sound like the player **met** the target. Another account reports a running clock during a dice lock. The two events overlap. There is no evidence the lock started the clock. Even exact words can give the wrong impression when split into fields.

In a partial release, only 433 of 10,470 player accounts had a separate condition and response. We [registered a development comparison](detail-plan.md) on 55 accounts that passed calibration and survived the model checks. A separate assistant read the source passages first, then the English statements. It judged that 50 statements could provide both roles. We sent only the English statements to Flash, once per output format. The assistant then checked 81 distinct pairs in shuffled order with the methods hidden.

| Method | Usable per 55 | Passed among emitted | No pair supplied | Invalid | Added CNY |
| --- | ---: | ---: | ---: | ---: | ---: |
| Previously populated fields | 2 | 2/5 | 49 | 1 | 0 |
| Copy two phrases | 36 | 36/46 | 0 | 9 | 0.023452 |
| Return inclusive word positions | 31 | 31/47 | 0 | 8 | 0.021977 |

Six records already had both fields. One failed the stricter alignment rules and three lost essential context when read alone. The original screen assessed these fields alongside the complete record. On the two new methods, 27 accounts passed both, nine passed only with copying and four only with positions. The reviewer accepted one copied pair after initially judging the account unsuitable. No method requested a retry. Neither new method returned an empty object, even for the five initially doubtful cases.

This result matters for the interface. Use the fields to find a record. Read the full statement before transferring an idea. The [masked judgments](../../eval/v04/details/judgments.tsv) preserve all failures. The [summary](../../eval/v04/details/summary.json) maps each method to them. Run `uv run --frozen python -m scripts.studio.field.details` for an offline replay. The released source includes the new completion texts, which were generated from public English paraphrases. The original review bodies stay private.

The study draws on work about [finding text spans](https://aclanthology.org/2022.emnlp-main.264/) and [answering only when the text permits it](https://aclanthology.org/P18-2124/). It tests two output formats on a favorable development sample. It does not estimate accuracy on the full collection. No generated pairs entered the main dataset, index or final precision sample.

### Does a second reading help?

We [registered a separate test](shortening-plan.md) of the copying method with another Flash request to check context. All 87 accounts came from earlier source checks. The statements and source passages were disjoint from the 55 development accounts. Nine of the 81 games overlapped. The same assistant judged 76 suitable before seeing any proposed pairs. Flash abstained twice, gave 13 invalid pairs and emitted 72 valid ones. The reviewer assessed all 72 with the additional verdicts hidden.

| Additional check | Assistant passed | Assistant withheld | Total |
| --- | ---: | ---: | ---: |
| Keep | 38 | 15 | 53 |
| Withhold | 7 | 12 | 19 |
| Before the check | 45 | 27 | 72 |

The proportion usable among emitted pairs rose from 45/72 (62.5%) to 38/53 (71.7%). Usable pairs per input fell from 45/87 (51.7%) to 38/87 (43.7%). At the observed tariff, the first requests cost an estimated CNY 0.037578 and the additional check cost CNY 0.018910. It caught 12 errors, removed seven useful pairs and missed 15 errors. The [judgments](../../eval/v04/details/check-judgments.tsv) and [paired results](../../eval/v04/details/check-summary.json) include all decisions. Replay with `uv run --frozen python -m scripts.studio.field.shortening`.

One failure was our own parser. In case `40a04a4cc06b8ec3`, the copied answer ended in `5%`. Trimming punctuation reduced the percentage to `5`. The model accepted this altered pair. We preserved the failure in the experiment. The corresponding released observation has neither optional phrase. A separate [release check](../../scripts/studio/field/quantities.py) now rejects unmatched excerpts and cuts through numbers, including adjacent percentages, signs, decimals and fractions. It cannot recover a missing goal, actor or unit expressed in another word. Review the original statement. No test phrases were substituted into production.

## How to audit a release

Run `make studio-field`. The [machine-readable audit](../../eval/v04/field/audit.json) reports initial assessment counts under `source_assessment`, including separate denominators for each field, genre and channel and all quota shortfalls. The [test sheet](../../eval/v04/field/precision-test.tsv) is the record of individual decisions. See the [discussion review plan](discussion-plan.md) for the additional forum population and [article validation](wiki.md) for Wikipedia. Each has its own assessment frame.

A record outside these samples has model checks only. Most titles were lightly sampled. A fixed quota per channel gives a different distribution from the collected data. A title can appear in two channels. Business outcomes, enjoyment, population sentiment, player identity and whether a patch worked remain outside the claim. Revisit the source and reproduce the relevant conditions before relying on a high-impact detail.
