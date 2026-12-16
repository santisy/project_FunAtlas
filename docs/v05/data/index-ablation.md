# What does the second Decision cutoff exclude?

In development, removing the cutoff raised the number of candidates from 459 to 784. Both readers fully endorsed **174 of 200** sampled additions (87.0%). The 95% interval runs from 81.6% to 91.0%, including rates below the 85% target.

**Confirmation pending.** The development readings cannot establish whether the prospective requirements are met.

The [registered trial](../../../research/data_recovery/index-ablation-plan.md) keeps the first Decision passage screen. Both methods use the same draft, source anchors, first Flash check, blind reread and final scope check. The control also requires a high enough second Decision score. The alternative continues drafts with a valid low score. Missing scores, failed requests and unfinished checks stay on hold.

The [earlier cost study](production-cost.md) motivated this test. The original outcomes for the [development panels](breadth.md) were already known. The 4,096 priority passages in blocks 27–34 were reserved for confirmation before any output from those blocks was available. Block numbering starts at zero.

## Candidate counts before masked review

| Frame | Blocks | Priority passages | With cutoff | Without cutoff | Extra | Extra as % of passages |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Development | 0–10 | 5,632 | 459 | 784 | 325 | 5.8% |

Both counts include all control candidates. The difference measures extra machine candidates before review. No record enters an edition through this comparison.

## How to read the results

Two isolated AI readers judged a single masked draw of up to 200 extra candidates and 40 drafts still held by later checks per frame. Each cell shows joint endorsements over drafts read, the percentage and a descriptive 95% Wilson interval in percent. Support means the source backs the claim. Core also requires value to a designer. Full adds every supplied field. A split vote counts against endorsement.

Only the **extra candidates in confirmation** count toward the registered rule. It requires at least **80** readings, **90%** joint core endorsement and **85%** joint full endorsement. It uses the observed rates. Meeting all three would support a separate test on unseen inputs. The rule makes no adoption or release decision.

The [classifier](../../../research/data_recovery/precision.py) records the first score below its threshold, testing topic (0.25), reporting mode (0.25), scope (0.65) and design value (0.70) in that order. The objection and source pool tables describe the same readings. The public files give the total drafts continued for each objection but only identify the objection on sampled candidates.

## Development

Of 1,534 low-scoring drafts, 1,105 stopped at the blind reread and 104 at the scope check. The remaining **325** (21.2%) became extra candidates. They make up 41.5% of all candidates without the cutoff.

Among the extra candidates, **26 of 200** lacked two full endorsements. Both readers withheld full endorsement on 16 and split on 10. Of the 191 with two core endorsements, 17 had a field that at least one reader rejected. The draw left 125 extra candidates outside the audit. Among held drafts, 21/40 received two full endorsements.

| Group | Support | Core | Full |
| --- | ---: | ---: | ---: |
| **Extra** | 193/200 · 96.5% (93.0–98.3) | 191/200 · 95.5% (91.7–97.6) | 174/200 · 87.0% (81.6–91.0) |
| **Held** | 31/40 · 77.5% (62.5–87.7) | 30/40 · 75.0% (59.8–85.8) | 21/40 · 52.5% (37.5–67.1) |

The classifier first objected to reporting mode on 410 drafts. The extra sample contained 5 of them, of which 2 received two full endorsements. Such subgroup results cannot establish a new cutoff.

| First low score | Drafts continued | Extra or held | Support | Core | Full |
| --- | ---: | --- | ---: | ---: | ---: |
| Topic | 642 | Extra | 29/29 · 100.0% (88.3–100.0) | 29/29 · 100.0% (88.3–100.0) | 26/29 · 89.7% (73.6–96.4) |
| Topic |  | Held | 18/21 · 85.7% (65.4–95.0) | 18/21 · 85.7% (65.4–95.0) | 13/21 · 61.9% (40.9–79.2) |
| Mode | 410 | Extra | 4/5 · 80.0% (37.6–96.4) | 4/5 · 80.0% (37.6–96.4) | 2/5 · 40.0% (11.8–76.9) |
| Mode |  | Held | 6/10 · 60.0% (31.3–83.2) | 5/10 · 50.0% (23.7–76.3) | 2/10 · 20.0% (5.7–51.0) |
| Scope | 210 | Extra | 67/70 · 95.7% (88.1–98.5) | 65/70 · 92.9% (84.3–96.9) | 61/70 · 87.1% (77.3–93.1) |
| Scope |  | Held | 4/6 · 66.7% (30.0–90.3) | 4/6 · 66.7% (30.0–90.3) | 4/6 · 66.7% (30.0–90.3) |
| Value | 272 | Extra | 93/96 · 96.9% (91.2–98.9) | 93/96 · 96.9% (91.2–98.9) | 85/96 · 88.5% (80.6–93.5) |
| Value |  | Held | 3/3 · 100.0% (43.9–100.0) | 3/3 · 100.0% (43.9–100.0) | 2/3 · 66.7% (20.8–93.9) |

| Pool | Extra or held | All in group | Support | Core | Full |
| --- | --- | ---: | ---: | ---: | ---: |
| First draw | Extra | 204 | 124/127 · 97.6% (93.3–99.2) | 123/127 · 96.9% (92.2–98.8) | 112/127 · 88.2% (81.4–92.7) |
| First draw | Held | 759 | 22/28 · 78.6% (60.5–89.8) | 22/28 · 78.6% (60.5–89.8) | 17/28 · 60.7% (42.4–76.4) |
| Extension | Extra | 35 | 22/22 · 100.0% (85.1–100.0) | 22/22 · 100.0% (85.1–100.0) | 21/22 · 95.5% (78.2–99.2) |
| Extension | Held | 136 | 2/2 · 100.0% (34.2–100.0) | 1/2 · 50.0% (9.5–90.5) | 0/2 · 0.0% (0.0–65.8) |
| Recovery | Extra | 86 | 47/51 · 92.2% (81.5–96.9) | 46/51 · 90.2% (79.0–95.7) | 41/51 · 80.4% (67.5–89.0) |
| Recovery | Held | 314 | 7/10 · 70.0% (39.7–89.2) | 7/10 · 70.0% (39.7–89.2) | 4/10 · 40.0% (16.8–68.7) |

[Input counts](../../../research/data_recovery/audits/index-development-sources.json) · [Draw](../../../research/data_recovery/audits/index-development.json) · [Masked ratings](../../../research/data_recovery/audits/index-development-ratings.tsv) · [Results](../../../research/data_recovery/audits/index-development-results.json) · [Strata](../../../research/data_recovery/audits/index-development-strata.tsv) · [Stratified results](../../../research/data_recovery/audits/index-development-strata.json)

<!-- SHA-256 index-development-strata.json 46de4f5d71e231a8851a5b3665b2235f3d4af8e9964dcf49d4bf764f87e87d97 -->

## Limits and reproduction

These passages were prioritized and games can recur. Related AI readers can share errors. The intervals treat drafts as independent and do not account for those dependencies or comparisons across many small groups. A handful of readings can leave a wide range of plausible rates. Unsampled candidates have unknown quality. The sampling rates differ, so pooling extra and held samples would give a misleading estimate for all drafts. The trial does not measure savings from skipping a classifier call.

Run `python -m research.data_recovery.index_report` from the repository root to verify this report offline. It checks the public file hashes, coverage blocks, counts and paired votes, and recalculates each interval. The public files cannot verify the original text, private sampling keys or provider replies. Use `--write` to regenerate this page once the complete confirmation audit is available.
