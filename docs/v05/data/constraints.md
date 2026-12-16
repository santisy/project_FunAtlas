# Separating format, labels and unsupported detail

The previous [unprompted label test](independent.md) missed both quality
targets. A tighter [precision experiment](../../../research/data_recovery/precision-plan.md)
failed earlier in the pipeline. Of 2,520 passages, the writer skipped
1,548, produced 836 schema failures and 135 malformed shapes. The only
structurally acceptable draft failed topic review. Output was **zero**.
The private trace and input [seal](../../../research/data_recovery/audits/precision-input.json)
retain the failure. No repair of these replies entered another trial.

Two format-only probes on 120 previously exposed items yielded 15 and 79
valid drafts respectively. The second used a complete clause format and
extra instructions on specificity. The next
[protocol](../../../research/data_recovery/constraints-plan.md) used that
prompt on 2,160 previously unused priority passages. Each of three pools
and six cohorts contributed 120. Both probes are development evidence.

| Stage | Count |
| --- | ---: |
| New priority passages | 2,160 |
| Complete drafts with source anchors | 1,185 |
| First reviews completed | 1,184 |
| Reached independent classification | 712 |
| Passed all pre-scope checks | 179 |
| Masked passes reviewed twice | 160 |
| Masked held proposals reviewed twice | 40 |

One first-review request lacked a final response. Its reservation and
transport hold are preserved. No second submission was made for that
unknown outcome.

The two AI readers agreed on the fields of 156/160 passing proposals.
They agreed on support for 144 and usefulness for 155. Their intersection
was **139/160 (86.9%)**, below the 90% core target. All 139 also received
joint field approval, exceeding the 85% all-fields target. The protocol
required both. **This trial failed.** The [full results](../../../research/data_recovery/audits/constraints-results.json)
and [masked votes](../../../research/data_recovery/audits/constraints-ratings.tsv)
include the held cases, 16 of which had two full endorsements.

A new [scope reader](../../../research/data_recovery/entailment.py)
evaluates the original passage and the English sentence alone. In a
retrospective diagnostic it retained 113 of those 160, with 109 full
endorsements. It lost 30 endorsed records. On the earlier independent
classification test it retained 110 of 160 with 99 full endorsements,
losing 35. These are development results only. All trial inputs remain
excluded. The [breadth study](breadth.md) tests the new reading separately.
