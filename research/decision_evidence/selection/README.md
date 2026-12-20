# Can agreement rescue the advice?

What happens if we keep a reference only when the model selects it for both the original brief and a rewritten query? In a replay of saved answers, the share of directly relevant records among retained selections rose **from 49/145 (33.8%) to 17/28 (60.7%)**. It discarded 32 direct matches and kept all three repeated rule objections. Net preference against unaided answers fell by 4.17 percentage points, with a 95% batch interval from −10.65 to +2.31. We would leave this filter off. The interval also allows a small improvement.

## What changes

This exploratory replay uses the [existing comparisons](../transfer/outcomes.md). The original aggregate results were known before the [plan](plan.md) for these cuts. The writer received one selected source at a time. For each brief, keep exactly the old proposal if its source qualifies. Otherwise return the saved unaided response. Comparing that response with itself contributes zero. Count all 216 assigned slots, including six missing briefs and 65 abstentions by the original reader. The missing proposal on one selected slot remains unresolved. No new generation, new votes, parameter search or fresh validation set.

The first five rows below can be computed from source identities and roles alone. For the second row, compare the reader's choice with the first result of hybrid retrieval. For the next two rows, compare the selection for the original brief with that for the rewritten search. The same reader model and overlapping shortlists may produce agreement. Neither repeat is outside corroboration. The player role includes reviews and discussions.

| Keep | Picks | Games | Direct | Wins | Losses | Unresolved | Flags | Net pp on 216 | 95% interval by batch |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| All selected | 145 | 116 | 49 | 34 | 30 | 152 | 3 | +1.85 | −6.48 to +9.26 |
| Same record as first hit | 11 | 11 | 3 | 4 | 2 | 210 | 0 | +0.93 | −1.39 to +3.24 |
| Same record after rewrite | 28 | 23 | 17 | 5 | 10 | 201 | 3 | −2.31 | −6.94 to +1.85 |
| Same game after rewrite | 29 | 24 | 17 | 6 | 10 | 200 | 3 | −1.85 | −6.48 to +2.78 |
| Player account | 117 | 95 | 42 | 26 | 27 | 163 | 1 | −0.46 | −8.80 to +7.41 |

The exact-record filter removed 20 losses and 29 wins. The **Picks** column counts retained selections, whereas wins, losses and unresolved slots always add up to 216. **Net pp** is 100 × (wins − losses) / 216. On the 104 intact briefs outside the earlier readings, 26 of 72 selections were direct and the unfiltered comparison yielded 18 wins and 14 losses. Requiring the same record kept nine direct matches among 13 selections, two wins and four losses. These 104 slots overlap the full comparison.

## What a filter cannot fix

The following rows require knowledge acquired during review. The rows overlap except for the first two, which partition selections. Separate judgments cover direct relevance, faithful use and material contribution. None of those judgments is an input to the filters above.

| Review-only condition | Picks | Direct | Wins | Losses | Unresolved | Flags | Net pp on 216 | Best possible pp if every loss could be identified |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Rated direct twice | 49 | 49 | 8 | 10 | 198 | 2 | −0.93 | +3.70 |
| Remaining selections | 96 | 0 | 26 | 20 | 170 | 1 | +2.78 | +12.04 |
| Judged faithful | 110 | 42 | 27 | 23 | 166 | 3 | +1.85 | +12.50 |
| Material use judged | 57 | 25 | 13 | 14 | 189 | 2 | −0.46 | +6.02 |

For a fixed collection of saved proposals, a filter could at best keep every win and avoid every loss. The +10 point threshold on 216 slots requires **at least 22 more wins than losses**. Even perfect knowledge of the outcomes of the 49 direct selections could retain only eight wins. This bound does not apply to new advice, a different reader, other selection criteria, a new task population, a different judge or people playing the results. The other 96 selections include ambiguous judgments. Their wins do not establish a benefit from irrelevant advice.

## Verification

Use the packet root with Python 3.13 and NumPy.

```sh
python -m research.decision_evidence.selection.analyze
```

The script verifies the plan digest and aligns [source selections](../evidence/followup.json), [proposal metadata](../evidence/decisions.json) and [both ballot orders](../evidence/decision-ballots.json). For each retained set it records the digest of the sorted list of assigned IDs. The [result](../evidence/selection-check.json) includes all rows in both populations. Each group header prints the counts of slots, writing batches, missing briefs, abstentions and wins needed above losses. The following columns give selections, titles, direct judgments, wins, losses, unresolved, repeated rule flags, net points and interval endpoints, change from the unfiltered policy and interval endpoints, and the hindsight ceiling.

The analysis reuses the [scoring code](../metrics.py) and 10,000 paired whole-batch draws with seed 1702. The 36 original clusters fall to 35 in the subset. Intervals are descriptive, with no correction across these filters. The selection reader, advice writer and judges used one pinned Flash deployment in separate calls. A flag means two judgments objected to the same proposal. Private prose was withheld, so a reader can check the arithmetic and alignment but cannot independently judge what the writer meant.

The comparison is against the saved unaided answer only. A withdrawn answer has no newly measured comparison against the first search result. Even a positive value here would still leave the original multi-part release rule untested. The experiment left the engine unchanged.
