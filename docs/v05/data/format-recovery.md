# When the model returns incomplete fields

A malformed response leaves an open question. The [registered experiment](../../../research/data_recovery/format-plan.md)
preserves the original failure and changes only how the missing information is requested.
No record is released by this experiment.

For reviews, the writer sometimes supplied a single rule without classification or
text anchors. The test fixes that clause and asks for its missing fields. The answer
can still be a refusal. For announcements, the reviewer sometimes returned the
labels themselves when asked to judge each label. The test gives those questions
numbers and requires an explicit verdict for each one. All source and attribution
checks still apply. Earlier readings and negative verdicts are excluded.

## What the extra call recovered

The frame counts all original inputs in the study range. Eligible counts failures
of the specified shape. Tested is the number selected for another attempt.
Passed counts complete machine checks. Core requires both masked AI readers to
endorse support and usefulness. Full also requires both to endorse all fields.

| Arm | Frame | Eligible | Tested | Passed | Core | Full | Flash CNY | Held CNY |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Review development](../../../research/data_recovery/audits/format-review-development.json) | 8,192 | 831 | 320 | 11 | 10 | 9 | 1.05129536 | 0.00000000 |
| [News development](../../../research/data_recovery/audits/format-news-development.json) | 512 | 61 | 61 | 53 | 44 | 37 | 0.36094096 | 0.00000000 |
| [Review confirmation](../../../research/data_recovery/audits/format-review-confirmation.json) | 16,636 | 1,422 | 640 | 15 | 14 | 13 | 1.41799928 | 0.00000000 |
| [News confirmation](../../../research/data_recovery/audits/format-news-confirmation.json) | 3,831 | 560 | 560 | 487 | 438 | 414 | 1.57184324 | 0.00000000 |

In development, 235 of 320 review clauses prompted a refusal when a second
request required the missing source evidence. Only 9 of the 320 ultimately
received two full endorsements. Numbered announcement checks produced 53
machine candidates from 61 cases, but 16 of the 53 lacked two full endorsements.
The difference illustrates how improving the response format can leave errors in
meaning, attribution and labels. The populations and the interventions differ.

**Review development.** The two readers endorsed 9/11 candidates on all dimensions (descriptive 95% Wilson interval 52.3% to 94.9%). Of the held controls, 1/2 received both endorsements. The extra 450 Flash calls used 244,864 input tokens (128,384 cached) and 101,650 output tokens. [Masked votes](../../../research/data_recovery/audits/format-review-development-votes.tsv) · [Agreement](../../../research/data_recovery/audits/format-review-development-assessment.json)

**News development.** The two readers endorsed 37/53 candidates on all dimensions (descriptive 95% Wilson interval 56.5% to 80.5%). Of the held controls, 3/8 received both endorsements. The extra 61 Flash calls used 55,154 input tokens (36,224 cached) and 40,204 output tokens. [Masked votes](../../../research/data_recovery/audits/format-news-development-votes.tsv) · [Agreement](../../../research/data_recovery/audits/format-news-development-assessment.json)

**Review confirmation.** The two readers endorsed 13/15 candidates on all dimensions (descriptive 95% Wilson interval 62.1% to 96.3%). Of the held controls, 2/3 received both endorsements. The extra 808 Flash calls used 430,603 input tokens (232,832 cached) and 126,643 output tokens. [Masked votes](../../../research/data_recovery/audits/format-review-confirmation-votes.tsv) · [Agreement](../../../research/data_recovery/audits/format-review-confirmation-assessment.json)

**News confirmation.** The two readers endorsed 414/487 candidates on all dimensions (descriptive 95% Wilson interval 81.6% to 87.9%). Of the held controls, 39/73 received both endorsements. The extra 560 Flash calls used 500,517 input tokens (374,912 cached) and 359,685 output tokens. [Masked votes](../../../research/data_recovery/audits/format-news-confirmation-votes.tsv) · [Agreement](../../../research/data_recovery/audits/format-news-confirmation-assessment.json)

## Limits

The original passages, original screening requests and earlier Flash checks were
replayed. Only the additional Flash calls are priced here. They also appear in the
overall operator ledger. The charges exclude reader time and compute. Both readers
can share biases. Intervals are conditional on the small candidate populations.
Repeated games and correlated judgments reduce their usefulness for extrapolation.
The selected cases cannot establish recall on all reviews or the effect of a
mechanic on enjoyment.
