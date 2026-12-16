# How did blind readers rate the first claim review?

**Of 144 claims that passed the initial review, both AI readers found 99
supported and useful (68.8%). They endorsed all the supplied fields on just
56 of the 144 (38.9%).** The review also held back some good claims. Both
readers endorsed the statement and every field on 10 of the 36 holds they
examined.

## From passages to claims

The [development draw](../../../research/data_recovery/prefilter.md) covered
720 distinct reviews. Each of six genres contributed 60 passages from the
ranked selection and 60 from outside it. Each set of 60 included 40 English
and 20 Simplified Chinese passages. Each passage received one blinded AI
label in one of three packets. The readers saw only the passages.

The [v1 trial](../../../research/data_recovery/paired.py) attempted one English
claim per passage, including passages the screen would have deferred. The
table follows those same passage labels through all three stages. Of the
325 passes, 222 came from useful passages (68.3%), 73 from uncertain ones
(22.5%) and 30 from noise (9.2%).

| Passage label | Input | Proposed | Passed field review | Passed final review |
| --- | ---: | ---: | ---: | ---: |
| Useful | 414 | 341 | 326 | 222 |
| Uncertain | 155 | 130 | 111 | 73 |
| Noise | 151 | 81 | 44 | 30 |
| Total | 720 | 552 | 481 | 325 |

- **Drafting stopped 168 attempts.** The [extractor](../../../research/data_recovery/cards.py)
  skipped 66. Validation flagged 63 for copying too much wording, 18 for
  missing or invalid source evidence, 12 for malformed records, eight for
  language or safety checks and one for an added number.
- **Field review stopped 71 proposals.** It flagged 27 factual issues, 23
  vague claims, 14 invalid topic selections, four scope changes and three
  incorrect mechanics. It could also remove individual topics or optional
  phrases from claims that continued.
- **Final review held 156 claims.** The [contrast check](../../../research/data_recovery/review.py)
  at low reasoning effort flagged 44 additions, 33 changes to scope or
  limits, 32 actor changes, 20 changes in certainty or actuality and three
  weak observations. Another 24 reviews ended early. Those incomplete
  responses count as holds without a substantive verdict.

## What did the blind readers agree on?

The [sealed draw](../../../research/data_recovery/audits/development.json)
selected 144 of 325 passes and 36 of 156 final holds by a fixed hash. Five
sampled holds were incomplete reviews. Earlier exclusions had no final card
in the draw. Two AI readers independently saw a shuffled packet containing
the original passage, English statement and fields. They could see neither
the previous decisions nor the passage labels.

Each reader scored three questions separately. **Support** required the
passage to justify the statement, including who acted, what was possible,
the conditions, comparisons and scope. **Usefulness** required a concrete
play interaction, behavior, consequence or actionable constraint. **Fields**
required a grounded mechanic, reporting mode and every supplied topic, plus
a correct role for any condition or response. Missing optional phrases
carried no penalty.

Each reader’s combined vote requires both support and usefulness. **All
three** also requires that reader’s approval of the fields. **Neither** means
both readers declined the test, possibly for different reasons. Agreement
counts both yes and both no.

| Sample | Test | Both yes | A only | B only | Neither | Agreement |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Passed, 144 | Support | 128 | 3 | 1 | 12 | 97.2% |
| | Usefulness | 113 | 7 | 0 | 24 | 95.1% |
| | Fields | 63 | 6 | 6 | 69 | 91.7% |
| | Support and usefulness | 99 | 9 | 1 | 35 | 93.1% |
| | All three | 56 | 3 | 5 | 80 | 94.4% |
| Held, 36 | Support | 21 | 1 | 4 | 10 | 86.1% |
| | Usefulness | 26 | 2 | 1 | 7 | 91.7% |
| | Fields | 15 | 0 | 2 | 19 | 94.4% |
| | Support and usefulness | 14 | 2 | 5 | 15 | 80.6% |
| | All three | 10 | 1 | 3 | 22 | 88.9% |

Across the 180 cards, the readers agreed on support for 171, usefulness
for 170 and fields for 166. Cohen’s kappa was 0.801, 0.827 and
0.844 respectively. The two groups had different sampling fractions. Pooled
agreement describes this packet. These AI readers could share mistakes,
and no human adjudicated their decisions.

## Where did the errors arise?

Of the 99 passes both readers endorsed for support and usefulness, they
agreed on the fields for 56, split on six and both rejected the fields for
37. Of those 37, **30 had no optional phrases** and **20 carried only one
topic**. These groups overlap. Dropping optional phrases or extra topics
alone would leave errors in the remaining fields.

The readers’ explanations illustrate how a plausible tag can overstate a
claim. Difficulty alone gives no evidence of a change across stages. A
complaint about confusion may leave the information a player needed
unspecified. Reporting mode also matters. A general description of a
possible action can be faithful while the assigned mode implies the writer
personally took it. The field vote covers the whole set, so these examples
cannot establish separate error rates for each field.

The passage label helped distinguish stronger claims in the audited passes.
Both readers endorsed support and usefulness for 80 of 96 from useful
passages, 18 of 37 from uncertain passages and one of 11 from noise. Adding
fields reduced those counts to 47, eight and one. A passage screen alone
cannot check wording or labels that the extractor adds later.

## Could another filter catch these errors?

As a **post hoc illustration** on the same 144 passes, we required a
[Google Decision 2 score](../../../research/data_recovery/fidelity.py)
of at least 0.5 on each listed question. This second check scored the
completed card against the passage.

| Questions required | Kept | Both endorsed the claim | Both endorsed all three | Neither endorsed all three |
| --- | ---: | ---: | ---: | ---: |
| No additional check | 144 | 99 | 56 | 80 |
| Play detail and support | 124 | 92 | 52 | 64 |
| Above plus every supplied field | 36 | 30 | 22 | 11 |

The stricter check lost 34 of the 56 complete endorsements. Of the 36
remaining cards, 11 still failed the combined test for both readers and
the readers split on three. This development comparison uses the same cases
that exposed the errors. It cannot establish performance on fresh data.

## Verify offline

The [aggregate results](../../../research/data_recovery/audits/development-results.json)
include the tables and input file digests. The first command checks public
totals and synthetic edge cases. The second needs the private development
files.

```sh
.venv/bin/python -B -m pytest -q tests/studio/test_claim_report.py
.venv/bin/python -B -m research.data_recovery.claim_report
```

The [report script](../../../research/data_recovery/claim_report.py) verifies
the sealed files, reconstructs request hashes and the blind draw, checks
source spans and card contents, and joins each reader by the masked item
key. It compares the result byte for byte with the saved aggregate. It
uses the recorded outcomes without contacting providers or reopening their
response ledgers.
