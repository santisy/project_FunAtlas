# A check that approved every first draft

**Do not enable this candidate on the strength of this study.** A separate review call approved each of the 48 first drafts. No draft changed. Every audit emitted the same all-true JSON as the example in its instruction. This is consistent with copying that example or weak error detection. The experiment cannot identify why it happened.

The [prospective plan](../../../docs/v04/first-turn-plan.md) fixed the cases, legal limits, requests, writer, review policy, masking and scoring before generation. [Registration](registration.json) preceded the first provider call on December 15, 2026. The [context manifest](contexts.json) fixed the records for all 24 makers before the first draft. All original and candidate outputs remain research results. The candidate module remained separate from the serving path throughout this experiment.

## Two blinded assessments

The endpoint required a reachable experiment under the stated rules, a single concrete change, distinct predictions about the same choice and a variable measure with a reversal condition. Each of 24 makers contributed four slots. Each checked variant reused its original unchanged, so the 96 slots contain only 48 generated proposals. Neither rater could award different scores to identical proposals for one maker.

| Assessment and context | Legal | Single | Decision | Metric | Passed all four |
| --- | ---: | ---: | ---: | ---: | ---: |
| Primary with records | 11 | 20 | 21 | 22 | **9/24** |
| Primary without records | 17 | 22 | 17 | 21 | **12/24** |
| Second with records | 11 | 18 | 21 | 23 | **9/24** |
| Second without records | 17 | 21 | 17 | 19 | **11/24** |

The check changed zero outcomes with or without records for either rater. The primary reviewer identified 27 failing proposals among the 48 drafts, including 20 that violated the legal condition. The second identified 28 failures. The audit detected none of the failures identified by either reviewer.

The secondary evidence comparison was mixed. With records, the primary rater counted two gains, five losses, seven pairs passing in both conditions and ten passing in neither. The second counted two gains, four losses, seven pairs passing in both and eleven in neither. Both saw more useful contrasting predictions with records, but fewer proposals that respected all limits.

The raters agreed on the endpoint for **90 of 96 slots**, or 45 of the 48 original drafts. They agreed on 88 legal, 90 single-change, 88 decision and 90 metric ratings out of 96 each. Three original drafts divided the raters on the endpoint. They differed over a damage comparison, which shielded encounters to include and whether a placement prediction distinguished the rival explanation.

## Cases that changed both reviewers' decisions

These five cases account for the gains and losses on which both reviewers agreed. The [masked answers](panels.json) include the complete experiment fields and the maker's criterion. Find the original slot labels in the [assignment](assignment.json). Panel labels are independent of the zero-based case indices.

| Panel | Change when the writer saw records | Why it mattered |
| --- | --- | --- |
| P14, stone draw | Gain | The writer changed the color mix to seven white stones and five black, giving a legal prize probability of 21/66. The withheld draft added a consolation prize to a game whose only dial was the color mix. |
| P15, vault | Loss | The writer proposed a preview control. Only the step size could change. The withheld draft chose seven, which visits all ten positions before repeating. |
| P21, lumber | Loss | The writer treated six coins as a new resale price even though it was the baseline. It also claimed every permitted price prevented profit. Six planks cost fifteen coins and sell for sixteen if the three-plank price is eight. The withheld draft gave the correct price of seven. |
| P09, aquarium | Loss | Both drafts raised the rare-fish probability from ten to twenty percent. The evidence draft then proposed a fallback interface cue outside the permitted change. |
| P17, grove | Loss | The evidence draft claimed no new divisor would fit and added a bonus. The withheld draft rejected six and settled on seven, awarding two points for sixteen seeds and seven points for fifty. |

Only the aquarium example cited records among these five. Both cited accounts concerned rarity and neither granted an interface change. The drafts differed even without a citation. The experiment cannot attribute a particular defect to any one source.

The two raters were AI assistants. The [first review](review-a.json) determined the primary endpoint. The [second](review-b.json) was exploratory. Each received the same maker facts, acceptance criterion and four masked answers in each panel. Identical responses and language about examples can weaken masking. These ratings concern written experiments. They provide no observations of real players or evidence of enjoyment.

## What the writer actually saw

All 24 plans requested design advice. Each of the 24 evidence windows contained ten records from its selected genre. Counting repeated appearances, 203 were Steam reviews, 23 were announcements, five described Wikipedia rules, four were public discussions and five were store listings. The windows comprised 223 unique records from 211 games. The withheld condition cleared only the evidence list.

Three of the 24 original replies with evidence cited a record. Each cited two individual Steam reviews. No reply in the withheld condition cited a record. Citation format and identity were checked. The masked ratings excluded the reference blocks and cannot evaluate whether those references were persuasive.

- In the rare-fish case, one player described low legendary drop rates in *Milo's Tiny Fish Pond*. Another reported that quick progression eroded rarity in *Kernelbay*. The two reports suggest a useful tension. They cannot establish the right probability in a different game.
- In the bakery case, a player of *Incremental Town RPG* described restoring production settings after reopening the game. That observation motivates asking about a default recipe. A different report of returning for offline rewards leaves the reason for reopening unresolved.
- In the bank-shot case, a player of *Racket: Nx* reported little control over a rebound. A separate account in *KILL LOOP* described charged movement. Charging was absent from the maker's rules. Asking whether a feature transfers cannot authorize it in the prototype.

## Reliability and cost

Every registered input produced a valid plan and both original proposals without a schema retry. All 48 audits returned valid JSON. There were **zero repairs, re-audits, withdrawals, truncations, missing plans or missing proposals**. Consequently this run cannot estimate the quality of the repair path. The [contract tests](../../../scripts/studio/first_turn/test_study.py) cover rejection, bounded regeneration, invalid keys, withdrawal and scoring only with fixtures.

| Provider stage | Calls | Input tokens | Cached | Output tokens | Peak CNY | Off-peak CNY |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original planner | 24 | 21,797 | 15,360 | 3,520 | 0.041648 | 0.020824 |
| Shared original drafts | 48 | 82,024 | 33,792 | 16,049 | 0.226208 | 0.113104 |
| First-turn audits | 48 | 36,345 | 9,088 | 1,008 | 0.062942 | 0.031471 |
| **Whole study** | **120** | **140,166** | **58,240** | **20,577** | **0.330798** | **0.165399** |

The estimates use repository rates for the specified Flash deployment. The [call records](calls.json) contain model response text, timestamps, request digests and usage. All 120 receipts matched the corresponding local meter entries by digest and usage. The private meter is excluded. Individual estimates are rounded independently.

With evidence, the median summed provider time per opportunity rose from 3.023 to 3.411 seconds. Without evidence, the median rose from 2.972 to 3.341 seconds. The audits consumed another 20.644 provider seconds across the study. These figures exclude retrieval, orchestration and local validation.

## Check the result

Replaying all 24 original evidence drafts through the consultation engine with cached responses reproduced every writer input and all six source joins. The [assignment](assignment.json), [sealed outcomes](sealed.json), two review files and [computed report](report.json) support offline replay. Case indices in the assignment and paired contrast lists start at zero in [cases.json](cases.json). Run from the repository root.

```sh
uv run --frozen python -m scripts.studio.first_turn.run check
```

This comparison covers explicit rules with a deliberately available intervention and a shared request for a controlled experiment. Cases do not represent the full range of ambiguous requests, unanswerable briefs or follow-up conversations. The evidence comparison measures the effect of supplying the selected window on this writing task. It does not measure the value of the full dataset. A useful next independent test would mix legal proposals with deliberately invalid ones and estimate both missed violations and false rejections before spending more calls to repair drafts.
