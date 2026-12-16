# Cost of screening the same passages

An inexpensive classifier can still cost more than the extraction work
it avoids. On the 1,080-passage confirmation set, the screen used
**USD 0.0205062** in Google input. After retaining six of the 84 predicted
deferrals for low-score auditing, skipping the other 78 would have avoided
**CNY 0.01605772** of Flash work. All 84 ended at Flash's first step with
a skip. No later reviewer calls were avoided. This comparison does not
show a net cost saving.

The more useful effect was prioritization. Reading 605 priority passages first
would have returned 117 of the 120 candidates. The other 475 passages contained
107 useful source labels, even though this extractor produced just three
passing accounts from them. A different extraction method could recover more.

| Same 1,080 inputs | Passages | Flash calls | Flash estimate in CNY | Google follow-up checks in USD | Candidate accounts |
| --- | ---: | ---: | ---: | ---: | ---: |
| Full control | 1,080 | 1,267 | 1.35128012 | 0.0198397 | 120 |
| Score at least 0.5 | 605 | 786 | 1.21726280 | 0.0193359 | 117 |
| Score at least 0.7 | 399 | 564 | 1.06039560 | 0.0167243 | 110 |
| Deferred by the revised rule | 84 | 84 | 0.01722488 | 0 | 0 |
| Deferred after the audit sample | 78 | 78 | 0.01605772 | 0 | 0 |

Rows overlap. The 0.7 cutoff is exploratory. Every strategy using the
Google screen must also pay for scoring **all** 1,080 inputs. The full
control ran every downstream check selected by each passage and proposal.
The smaller rows sum the corresponding recorded receipts, with no second
charge or assumption that changing request order would preserve cache hits
and latency. Snapshot list prices exclude discounts, tax and exchange
rates. These are modeled charges, not invoices.

## Separating the effect of the extractor

The first and single-topic workflows processed the same 720 development
inputs. Their repeated screening requests share the recorded Google
responses. The initial workflow used an independent post hoc diagnostic
on 481 proposals. It did not use this diagnostic to change those decisions.

| Workflow on 720 cases | Flash calls | Flash CNY | Google checks USD | Passes | Passes from useful sources | Passes from noise |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| First workflow | 1,753 | 1.89026300 | 0 in the decision path | 325 | 222 | 30 |
| Single operational topic | 837 | 0.87552252 | 0.0131638 | 77 | 76 | 0 |

Running the initial diagnostic used a further 287,022 input tokens, or
USD 0.0287022. A smaller count can conceal lost evidence. The new workflow
removed the 30 passes from noise but also reduced the count from useful
sources by 146. These are counts from the source labels, not independent
confirmation of wording. See the [first audit](claim-development.md)
and [replication audit](claim-confirmation.md) for the distinction.

## Token accounting and reproduction

For the confirmation control, 969,856 of 1,203,811 prompt tokens were
cache hits. The provider reported 274,482 generated tokens. At the
[DeepSeek Flash 1214 rates](https://api-docs.deepseek.com/quick_start/pricing/)
this contributed CNY 0.01939712 for hits, 0.23395500 for misses and
1.09792800 for generation. Every request here started off peak.
[Google Decision 2](https://cloud.google.com/model-garden/pricing) charges
for the passage and questions at USD 0.10 per million input tokens on
global Standard. The [paired results](../../../research/data_recovery/prefilter/paired-cost.json)
report the two currencies separately.

The [offline calculator](../../../research/data_recovery/paired_cost.py)
requires the operator's private completions and traces. It joins calls
by input digest, verifies checksums and prevents counting a response twice
within a control. The public file provides aggregate token counts and
price components for every row above.
