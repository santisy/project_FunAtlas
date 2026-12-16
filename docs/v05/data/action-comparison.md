# Recovering the action in a player's account

The [original trial](episode-trial.md) missed its targets. This [second experiment](../../../research/data_recovery/episode-revision.md) tested two revisions on the same 384 development passages. Each passage came from a different title and contained a first-person expression. The general-purpose writer marked none as an action the reviewer performed.

**Changing both the draft and the verification step recovered 24 credible accounts on this sample. Eleven of the 35 approvals still failed independent review.** A system that admits every approval would miss the registered standard. No observation from this study enters the index.

## Where errors survived

Two new AI readers per packet saw the passage and proposed account. Each pair judged support, design usefulness and accuracy of the highlighted fields independently. For competing descriptions of a single passage we used different reader pairs. Reviewers saw neither model verdicts nor game titles. We retained every split vote. The [157 masked votes](../../../research/data_recovery/audits/roles-development-votes.tsv) cover all structurally valid proposals, including rejected proposals.

| Procedure | Valid proposals | Model approvals | Both support the claim and its usefulness | Both also endorse the fields | Full among approvals, 95% Wilson interval | Fully endorsed among held proposals |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | 96 | 10 | 7 | 5 | 50.0% (23.7–76.3%) | 9/86 |
| Shorter verification | 96 | 38 | 14 | 8 | 21.1% (11.1–36.3%) | 6/58 |
| Revised writing and shorter verification | 61 | 35 | 25 | 24 | 68.6% (52.0–81.4%) | 16/26 |

The original and shorter verification shared the same 96 proposals and the same new pair judgments. The original experiment had obtained seven full endorsements from ten approvals. The new blind readers endorsed five of those ten. The two results describe different readings of a small sample. Neither replaces the other.

Removing extended reasoning from verification let all 96 checks finish. The original check had run out of tokens 36 times. Only eight of the resulting 38 approvals received full endorsement. The revised writer used natural past tense, a named situation and the reviewer's actual action. It also changed reasoning effort. Its better performance on this sample cannot identify which change mattered. The readers endorsed 16 of its 26 vetoes. These losses point to a second problem with verification even when the draft is usable.

## Decision and cost

A revision needed 16 approvals, 12 full endorsements, 90% joint support and usefulness, and 85% full endorsement among approvals. Both revisions failed. The [recorded decision](../../../research/data_recovery/audits/roles-development-audit.json) selects neither procedure. We leave the 1,152 confirmation passages untouched by these procedures. A plausible action in a review still does not establish how other players behave.

[Additional spending](../../../research/data_recovery/audits/roles-development-summary.json) was an estimated CNY 0.79524348 across 541 Flash calls, including 384 revisions to the draft and 157 shorter checks. Two calls did not finish normally. The earlier calls were reused. Amounts exclude the separate readers and are already included in the operating ledger.

Recompute the decision from public masked grades with the following command.

```sh
python -c 'from research.data_recovery.episode_comparison import public; print(public("development")["selected"])'
```
