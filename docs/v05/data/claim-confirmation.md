# Blind audit of the single-topic claims

**Both AI readers judged 118 of the 120 passing statements useful. They
found 95 both supported and useful (79.2%) and endorsed all the supplied
fields on 83 of those (69.2% of passes).** Both readers found 16 passing
statements unsupported. All 16 came from passages independently labeled
useful.

## What reached the audit?

The [confirmation sample](../../../research/data_recovery/confirm-plan.md)
held 1,080 distinct reviews across six genres. Each genre contributed 90
passages from the ranked selection and 90 from outside it, with 60 English
and 30 Simplified Chinese passages in each group. A blinded AI reading
assigned each passage one label based on the play detail in the source.

The [paired trial](../../../research/data_recovery/hybrid.py) attempted
extraction on every passage, including those flagged for deferral. A
proposal needed one topic and two verifiable source phrases. Google
Decision 2 then scored play detail, support and each supplied field.
DeepSeek Flash reviewed the proposals that cleared the score thresholds.

| Passage label | Attempted | Proposed | Reached final review | Passed | Both readers endorsed the whole card |
| --- | ---: | ---: | ---: | ---: | ---: |
| Useful | 653 | 340 | 184 | 119 | 83 |
| Uncertain | 229 | 7 | 3 | 1 | 0 |
| Noise | 198 | 0 | 0 | 0 | 0 |
| Total | 1,080 | 347 | 187 | 120 | 83 |

Of 653 useful passages, 119 yielded a pass. Both readers endorsed the
statement and all fields for 83 (12.7% of those passages). A useful source
can still produce a misleading summary. It can also contain more detail
than a single claim captures.

## Why did proposals stop?

- The extractor skipped 709 passages. Validation stopped 16 drafts for
  copying too much wording, four for malformed records, three for invalid
  evidence and one for an added number.
- The [score checks](../../../research/data_recovery/specific.py) stopped
  160 proposals. In order, the first score below its minimum was play detail
  for 24 (0.65), support for 86 (0.62), mechanic for zero (0.60), reporting
  mode for 15 (0.40) and topic for 35 (0.25). A score at the minimum passed.
- Final review held 67 proposals. It flagged nine additions, eight reporting
  modes, eight vague claims, five actor changes, five changes of scope or
  timing, three topic errors, two changes in certainty or actuality and
  one mechanic error. Another 26 reviews ended before a verdict.

Optional conditions and responses needed approval from the final reviewer,
a score of at least 0.70 and a length of 2 to 14 words. If one phrase
contained the other, both were removed. Among the 120 passes, all 25
conditions and 19 of 22 responses survived. Fifteen cards kept both.

## How did the readers grade the cards?

The [sealed audit](../../../research/data_recovery/audits/operational.json)
included every passing card after field removal. It also included a fixed
hash sample of 36 of the 227 held proposals, with their original fields.
Two AI readers independently assessed the shuffled cards against their
passages. They saw neither the decisions nor the source labels.

They used the [development rubric](claim-development.md). Support required
the passage to justify the actor, action, certainty, comparisons and limits
of the claim. Usefulness required a concrete play detail a designer could
investigate. Fields required the topic, reporting mode, mechanic and any
optional phrases to be grounded and correctly assigned. Missing optional
fields carried no penalty. Each reader voted separately on the three
questions. Combined tests require that reader to endorse every listed part.

| Sample | Test | Both yes | A only | B only | Neither | Agreement |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Passed, 120 | Support | 97 | 3 | 4 | 16 | 94.2% |
| | Usefulness | 118 | 0 | 2 | 0 | 98.3% |
| | Fields | 99 | 8 | 1 | 12 | 92.5% |
| | Support and usefulness | 95 | 3 | 6 | 16 | 92.5% |
| | All three | 83 | 6 | 5 | 26 | 90.8% |
| Held, 36 | Support | 26 | 2 | 1 | 7 | 91.7% |
| | Usefulness | 34 | 0 | 0 | 2 | 100.0% |
| | Fields | 17 | 4 | 0 | 15 | 88.9% |
| | Support and usefulness | 25 | 2 | 1 | 8 | 91.7% |
| | All three | 14 | 1 | 1 | 20 | 94.4% |

Agreement includes joint rejections. Reader B called every pass useful,
so the 98.3% agreement on usefulness matches the agreement expected from
the readers’ individual rates. Cohen’s kappa for that row is zero.

## What did the checks miss?

The readers flagged changes such as combining separate actions or
attributing a motive to a choice. Of the 95 passes both readers endorsed
for support and usefulness, they rejected the fields together on nine
and split on three. A general account of how play works can be mislabeled
as personal experience. Ending a round need not imply a failure or reset.
The combined field vote cannot isolate the contribution of each error.

The checks also withheld material both readers valued. Of 29 sampled
score rejections, both readers endorsed 22 statements and 13 complete
cards. All seven proposals held on topic score alone had jointly endorsed
statements, but only three had jointly endorsed fields. Of seven sampled
final review holds, both readers endorsed three statements and one
complete card. These small subsets leave substantial uncertainty about
the rest of the holds.

In [development](claim-development.md), both readers endorsed 56 of 144
audited passes including fields (38.9%). Here they endorsed 83 of 120
(69.2%). The trials used disjoint sources and different extraction and
review rules. Development sampled 144 of 325 passes and drew holds only
from the final review. This audit covered every pass and sampled holds
from both checks. The contrast cannot isolate the effect of a single
change. The confirmation design tested passage screening. This claim
audit remains exploratory, with possible shared AI errors and no human
adjudication.

## Verify offline

The [aggregate results](../../../research/data_recovery/audits/operational-results.json)
include counts by passage label, outcome and reporting mode. Public tests
need no private files. The [second command](../../../research/data_recovery/operational_report.py)
uses the sealed private files to reconstruct the passage packets and
request hashes, reparse the proposals, check the scores and retained
fields, rebuild the blind draw and verify the aggregate byte for byte.
It uses saved verdicts without opening provider ledgers or making requests.

```sh
.venv/bin/python -B -m pytest -q tests/studio/test_operational_report.py
.venv/bin/python -B -m research.data_recovery.operational_report
```
