# When do two reactions belong together?

In DICEOMANCER one player liked combining card keywords. Another struggled to read the crowded interface. They concern the same game and vocabulary. Do they support a trade-off between complexity and clarity? We retained this pair under its original label. A second reader pointed out that the first player praised an interaction and the second criticized its display. A maker could try clearer presentation while keeping every combination.

The [plan](contrast-plan.md) compares three ways to find useful pairs. The eligible pools covered 729 games, 1,459 positive observations and 8,332 combinations. There was just one negative candidate for 380 of the positive observations. Two model calls confirmed proposals for 89 positive observations from 71 games, leaving 1,370 without a confirmed proposal.

## How well did the selectors work?

We pooled 137 unique comparisons across all methods. An assistant read just the two statements, with order scrambled and the proposed subject, source keys, method and scores hidden. A pass required opposite responses to the same controllable design feature. The [judgments](../../eval/v04/contrast/judgments.tsv) and [scores](../../eval/v04/contrast/summary.json) include every sampled failure.

| Selection | Same starting observation | Excluding singletons | Separate top lists |
| --- | ---: | ---: | ---: |
| Two Flash checks | 10/40 | 8/36 | 10/40 |
| Word overlap | 8/40 | 6/36 | 7/40 |
| Vector similarity | 7/40 | 5/36 | 11/40 |

The matched comparison starts from anchors that already passed both Flash checks. With the same anchor Flash gained two passes over word overlap and three over vector similarity. Neither alternative had an exclusive pass in that comparison. With the same reading budget but independent title selection, the vector list yielded one more pass than Flash. The two lists shared only eight games and four exact pairs. We cannot rank the methods conclusively or estimate recall over all combinations.

## What the second reader changed

The first editorial pass examined all 89 proposed pairs and their labels. It retained 35. An independent reader had judged 42 of the 89 without those labels in the comparison above. A supplementary assessment covered the [other 47](../../eval/v04/contrast/followup.tsv) with the same masking procedure. This follow-up was added after registration. No pair was relabeled or removed.

| Original decision | Masked reading supports the pairing | Masked reading questions it |
| --- | ---: | ---: |
| Retain | 21 | 14 |
| Reject | 4 | 50 |

The tasks differ. A misleading label can sink an otherwise interesting comparison at the first stage. Both readers were coding assistants. Neither establishes that the accounts came from comparable builds or represent a population. The [joined decisions](../../eval/v04/contrast/review.json) preserve both assessments. The offline explorer displays the second rationale next to each published pair. Use **Pairing supported twice** to start with the 21 strongest candidates or **Pairing disputed** to inspect disagreement.

## Reproduce the counts

```sh
uv run --offline --frozen python -m scripts.studio.field.contrast_study
uv run --offline --frozen python -m scripts.studio.field.contrast_reviews
```

The first command replays the published cosine values and judgment file. Add `--verify-vectors` to recompute the vector scores with the pinned encoder installed. The second command rebuilds both masked panels, verifies their digests and joins their decisions with the editorial ledger.
