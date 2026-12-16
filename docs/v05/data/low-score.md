# What does the screen miss?

There are two ways to lose a useful observation. A passage may never reach
the writer. A writer or checker may also fail to convert a promising
passage into a supported account. This comparison measures them separately.
All controls received the same extraction as the priority group.

## Read the original passages first

We drew 80 masked passages without replacement from each control group
in the [first coverage wave](../../../research/data_recovery/expansion/coverage.json).
Two isolated AI readers assigned one of useful, uncertain or noise using
the original alone. These two groups have different selection rules. Do
not extrapolate their equally weighted average to the full inventory.

| Selection | Available | Both useful | At least one useful | Both noise | Any joint label |
| --- | ---: | ---: | ---: | ---: | ---: |
| Low tail kept for audit | 557 | 2/80 | 2/80 | 71/80 | 79/80 |
| Highest remaining score for games without a priority passage in this wave | 777 | 26/80 | 32/80 | 18/80 | 67/80 |

The descriptive 95% Wilson intervals for joint usefulness are 0.7–8.7%
and 23.2–43.4%. The second group is especially important for coverage.
A missing priority passage in this wave does not mean the game has no
older review notes. See [masked labels](../../../research/data_recovery/expansion/low-score.tsv)
and [agreement](../../../research/data_recovery/expansion/low-score-results.json).

## Follow the same passages through extraction

Of all 1,334 controls, 1,257 prompted an abstention, 62 produced a complete
draft, 17 reached independent classification and one passed every check
including individual review. That observation came from the second group.
It was outside this 160-passage reading. Among the 28 passages jointly
marked useful, 25 prompted an abstention, one had malformed fields and
two failed topic checks at different stages. [All 160 outcomes](../../../research/data_recovery/expansion/low-score-trace.json)
are retained.

We then [specified two alternatives](../../../research/data_recovery/low-score-plan.md)
and replayed all 160 cases. One enabled reasoning on the original writer.
The other asked for a short feature paired with a single concrete detail.
All subsequent checks and refusal rules stayed fixed.

| Writer | Proposals | From the 28 | Passed first check | Passed all | Flash CNY off-peak / peak | Decision USD after screen |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | 4 | 2 | 1 | 0 | 0.052 / 0.104 | 0.000087 |
| Reasoning | 9 | 7 | 5 | 0 | 0.158 / 0.315 | 0.000447 |
| Compact | 31 | 16 | 6 | 0 | 0.119 / 0.239 | 0.000529 |

Each arm also used the same USD 0.0029361 in first-stage Decision
receipts. Price estimates use each arm's token counts, including held
responses. Shared calls are replayed. Do not sum the hypothetical arms to
estimate new spend.

The compact writer produced more proposals, but 22 of them failed the
first topic check. The only record to reach the final scope check lacked
specificity. Neither alternative earned a release. The [complete
diagnostic](../../../research/data_recovery/expansion/low-score-trial.json)
keeps all skip and failure reasons. These outcomes support retaining
[searchable leads](lead-index.md), checking the fit of the vocabulary,
and inspecting context before spending on more retries. A research lead
cannot be cited as a verified mechanism.

## What was useful in those 28 passages?

After the writer comparison a third isolated AI reader classified all
160 originals without either of the first two judgments or the writing
results. The [single-label diagnostic](../../../research/data_recovery/expansion/low-score-categories.tsv)
distinguishes a complete interaction and observable result, a localized
assessment or request, a feature by itself, a broad judgment, product-only
commentary, missing context and other noise. This is an exploratory
reading. It does not override either earlier vote.

| Third reading | Both earlier readers saw value | Other passages |
| --- | ---: | ---: |
| Explicit interaction and result | 4 | 0 |
| Specific judgment or request | 11 | 3 |
| Isolated feature | 9 | 4 |
| Broad assessment | 3 | 82 |
| Outside the play experience | 1 | 31 |
| Missing context | 0 | 2 |
| Other noise | 0 | 10 |

Of the 15 with an explicit link or specific judgment and two earlier
usefulness votes, seven compact drafts failed the first topic check and
four were skipped. A useful investigation lead and a well-supported
statement with an accurate topic require different judgments. This
sample cannot tell whether an additional topic would suffice.

Run `python -m pytest -q tests/studio/test_low_score_trial.py` to recompute
the published comparison offline. An operator with the original material
can also replay `python -m research.data_recovery.low_score_trace` and
`python -m research.data_recovery.low_score_trial` without requesting any
new model output.
