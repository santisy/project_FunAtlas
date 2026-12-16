# Can a source check catch a misleading claim?

**The quick check found two exact source phrases for all 25 statements that
both readers rejected and passed every one of them.** A separate check that
asked for a specific discrepancy at low reasoning effort passed eight of those
25. It also withheld 24 of the 86 statements both readers endorsed. None of
these trials establishes a safe release rule.

## Who judged the claims?

All eight trials reused the same [masked panel](../../../research/label_recovery/README.md)
of 60 statements withheld over field issues and 60 matched published controls.
The original English statements came from 45 English and 15 Simplified Chinese
pairs across six genres. Two assistant readers independently assessed full
support and concrete design usefulness. A yes required both. The primary reader
endorsed 87 statements and the second endorsed 94. They agreed on 86 positives
and 25 misses. Of the nine remaining statements, the primary reader alone
endorsed one and the second reader alone endorsed eight.

All 120 statements, including the controls, count as **calibration only**.
The readers can share errors. There was no human adjudication. Repeated
comparisons on this matched sample cannot estimate accuracy on fresh claims,
the wider unresolved pool or newly written paraphrases. No record changed
publication status.

## Which claims passed?

Both yes, split and both no add up to the total passes for each trial. The
two individual reader columns overlap and count each reader's positives that passed.
All denominators include incomplete attempts. Lower counts in the both-no
column mean fewer passes that both readers disputed.

| Trial | Pass /120 | Both yes /86 | Split /9 | Both no /25 | Primary yes /87 | Second yes /94 | Validation failure or incomplete /120 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Labels and checks | 34 | 25 | 3 | 6 | 25 | 28 | 83 |
| Two witnesses, quick, one at a time | 117 | 83 | 9 | 25 | 84 | 91 | 2 |
| Two witnesses, low, one at a time | 94 | 69 | 5 | 20 | 69 | 74 | 4 |
| Two witnesses, low, four at a time | 96 | 71 | 3 | 22 | 71 | 74 | 16 |
| Contrast, off | 113 | 83 | 8 | 22 | 83 | 91 | 0 |
| Contrast, low | 74 | 62 | 4 | 8 | 62 | 66 | 11 |
| Strict, off | 103 | 78 | 6 | 19 | 79 | 83 | 17 |
| Strict, low | 63 | 49 | 4 | 10 | 49 | 53 | 10 |

**Labels and checks.** The [label workflow](../../../research/data_recovery/reading.py)
kept each statement fixed. It proposed fields in groups of five and reviewed
up to four proposals at a time. Two statements were skipped and 41 failed the
draft schema. The separate challenge passed all 77 proposals. The field review
returned 34 invalid field sets, eight other invalid results and one mode
objection. These validation failures across both stages accounted for 59 of
the 61 lost joint positives. Of 34 entries with a verified source span, 27
had both a condition and a response. The panel assessed the original claim
only. It provides no independent verdict on those fields or the topics.

**Witnesses.** The [two-phrase check](../../../research/data_recovery/grounding.py)
asked for one source phrase about the interaction and a different phrase about
its effect or evaluation. The phrases could overlap. Their UTF-8 byte offsets
and hashes make the cited text locatable. The quick check still passed all
21 claims that both readers marked unsupported. A phrase can occur verbatim
even when a claim changes the actor or turns a possibility into an actual
event. At four statements per request, four incomplete batches accounted for
16 withheld items, including 12 joint positives.

**Single-claim reviews.** [Contrast](../../../research/data_recovery/review.py)
asked for the narrowest supported fact and the strongest discrepancy. Strict
asked for an operation and a defect. Off and quick disabled reasoning. Low
enabled it and increased the output limit. The trials cannot isolate these
effects. All 17 exclusions for strict with reasoning off came from inconsistent
outputs. For contrast with low effort, 11 truncations accounted for six joint
positives, three splits and two joint misses. Of the 74 passes, both readers
endorsed 62 (83.8%) and both disputed eight (10.8%). Six of those eight failed
support for both readers. Among the 60 originally withheld statements this
method passed 32 of 42 joint positives, one of four splits and three of 14
joint misses.

## Reproduce the comparison offline

The [aggregate results](../../../research/data_recovery/calibration-results.json)
include trial file digests, costs, reasons for withholding and the subset
originally withheld. Counts for lack of support and lack of utility can overlap.
The validation column includes invalid schemas, fields, cues or verdicts,
inconsistent answers and unfinished responses. The 834 distinct saved requests
cost an estimated 1.64062520 CNY at the [recorded tariff](../../../research/data_recovery/receipts.py).
The count excludes unrelated receipts and the earlier panel study.

Run the first command from the repository root to check the public totals and
synthetic edge cases. The second requires the sealed private panel and linkage,
the eight trial files and the saved receipt database.

```sh
.venv/bin/python -B -m pytest -q tests/studio/test_claim_calibration.py
.venv/bin/python -B -m research.data_recovery.calibration_report
```

The [replay](../../../research/data_recovery/calibration_report.py) verifies
the panel and rating hashes, joins both readers by item, reconstructs each
request and checks its saved reply in read-only mode. It compares every
decision, field, batch position and source span with the saved trial and
checks the aggregate file byte for byte. It makes no network requests.
