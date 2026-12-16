# A cheap batch can produce expensive evidence

The second Decision score removed nearly half the endorsed observations
in this test. The first Decision screen was useful. These are two
independent decisions with different consequences.

The [registered comparison](../../../research/data_recovery/production-cost-plan.md)
reused the same 1,080 held-out passages as the
[earlier study](matched-cost.md). The new method includes a stricter
writer, first Flash verifier, blind Flash rereader and final scope check.
We replayed identical requests across branches. A screening branch pays
for all 1,080 passage scores, then sends 605 priorities to the writer.
A classification branch pays for a blind Decision classification only
after the first Flash verifier accepts a draft. The classifier does not
see the proposed topic or mode.

Two isolated AI readers saw every one of the **71** candidates from the
union of the four arms, shuffled with 40 held proposals. Neither saw
routing choices. Core endorsement requires both to approve source support
and value to a designer. Full endorsement includes all the fields. These
records remain outside the edition. The small candidate union cannot
meet the minimum of 80 independent readings for release qualification.

| Decision stages used | Written | Drafts | Reread | Scope check | Candidates | Core | Full |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Neither | 1,080 | 382 | 227 | 105 | 71 | 67 | 64 |
| Passage screen only | 605 | 351 | 215 | 102 | 70 | 66 | 63 |
| Classification only | 1,080 | 382 | 74 | 50 | 38 | 36 | 34 |
| Both | 605 | 351 | 72 | 49 | 37 | 35 | 33 |

| Decision stages used | Decision USD | Flash CNY off peak | Total CNY off peak / peak | CNY per 1,000 full endorsements off peak / peak |
| --- | ---: | ---: | ---: | ---: |
| Neither | 0 | 2.606 | 2.606 / 5.212 | 40.72 / 81.43 |
| Passage screen only | 0.02051 | 2.347 | 2.491 / 4.838 | 39.54 / 76.79 |
| Classification only | 0.02032 | 1.788 | 1.930 / 3.717 | 56.76 / 109.33 |
| Both | 0.03976 | 1.580 | 1.858 / 3.438 | 56.31 / 104.18 |

These prices use measured tokens including cache hits, the recorded
[Decision](https://cloud.google.com/model-garden/pricing) and
[Flash](https://api-docs.deepseek.com/quick_start/pricing/) rates, and
an **illustrative** CNY 7 per USD. Per-1,000 prices are normalized ratios.
Skipped and rejected inputs count. Replaying the same responses controls
for generation variation but cannot predict how a different order would
affect future cache hits. The four rows reuse calls and cannot be summed
to recover the bill. Neither reader cost nor storage is included.

Against Flash alone, the first screen saved **4.4% / 7.2% per batch**
and **2.9% / 5.7% per endorsement**. Sending the rest through the same
pipeline later would remove the saving. Using both Decision stages saved
28.7% / 34.0% per batch but **increased** cost per endorsement by
38.3% / 27.9%. Among the 33 candidates removed by the second score from
the priority group, 30 had two full endorsements. This result motivates
a [separately registered replication](../../../research/data_recovery/index-ablation-plan.md).

### Dependence on source selection

Each pool contains 540 inputs. In the previously ranked half, the first
screen kept 53 of 54 endorsements. Both checks kept 27. In the other
half, screening alone kept all 10, but both checks kept six. The actual
inventory has a different mix and also includes historical recovery
and additional Steam pages. The estimated savings cannot be applied
directly to the entire corpus.

### Reproduce

The [unit table](../../../research/data_recovery/prefilter/production-cost.tsv)
stores Flash costs in hundred-millionths of CNY at the off-peak rate and
Decision input tokens. The [masked ratings](../../../research/data_recovery/audits/production-cost-ratings.tsv)
link by the mask column. Recompute the [summary](../../../research/data_recovery/prefilter/production-cost.json)
with `python -m research.data_recovery.production_report`. An operator
with the private receipts can additionally replay the original requests
and verify every output using the same command with `--write`.
