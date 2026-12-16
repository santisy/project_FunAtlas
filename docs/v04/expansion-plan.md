# How should we spend the next batch of review checks?

Written 15 December 2026 at 20:29 UTC, before ranking the games or scoring any allocation strategy. This is a retrospective comparison. The original 1,244-game group and its supplemental sample were already processed. We knew 770 games had supplemental candidates, there were 56,934 candidates and the supplement added about 5,000 observations in a development build. Earlier counts used ten player notes as a depth threshold. No result from this exercise changes the collection or assessment policy.

## Question

Given a first pass over the same games, which titles should get a deeper reading? The primary outcome is the number of **additional games** with retained Steam accounts from at least ten distinct review documents and at least three distinct mechanic topics, under a cap of 10,000 supplemental candidate passages. Topics can overlap and this threshold only describes coverage. A title below it can still answer a particular question well.

## Information available to the selection policy

Use the `steam` sample of this field edition as the baseline. Count its retained review document keys, their topic union and the number of review candidates, including rejections. Use the historical catalog review count, the separately recorded listing assessment and the size of each `supplement` package. Each package contains all supplemental review and announcement candidates for one game. No ordering rule sees the supplemental outcomes, actual charges, forum notes, earlier editions or the other five game groups.

Compare the following orders. Break ties by ascending SHA-256 of the UTF-8 string `FunAtlas/v04/expansion/0/APPID`, substituting the decimal AppID.

* **Popularity** starts with higher catalog review counts. Missing counts come last.
* **Listing** puts games with a clear double loop first, then applies the popularity order within each group.
* **First-pass yield** starts with more distinct retained documents per review candidate. Use zero for an empty denominator.
* **Coverage gap** starts with the smallest positive value of `max(10 - documents, 3 - topics, 0)`, then higher first-pass yield. Put games already meeting both thresholds last.
* **Shuffled** uses the hash order with the `0` segment replaced by each integer 1 through 100. Report the mean for each count and expense and the range of additional qualifying titles. This range represents variation in order only.

## Accounting and limits

Take whole nonempty packages in order. Skip any package too large for the remaining allowance and continue. Also report caps of 1,000, 5,000 and 25,000 passages, and the full supplement. Measure passages consumed, packages, retained review notes, new game–topic pairs, games receiving their first retained review, newly qualifying titles and costs. Report the number of newly qualifying games that also have a clear listing. Sum only complete provider requests attributed exclusively to the selected supplemental packages. Reconcile the full amount to the sample ledger. Shared costs and initial reading costs stay separate.

We keep archived editorial judgments fixed even though sampling, shared prompts and provider caching might change in a real rerun. The caps bound candidate counts. Estimated costs are outcomes and can vary between policies. A gap-based policy deliberately optimizes one threshold and may miss useful breadth. The case mix in other groups differs. A prospective replication would need a new collection and independent assessments.
