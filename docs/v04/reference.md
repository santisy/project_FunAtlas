# Which planner found the intended source?

**Keep the original primary planner.** On 36 held-out questions it placed the designated record in the first five results 32 times. The candidate did so 30 times. The [decision rule](reference-plan.md) required at least a tie on each set, a gain on either, no extra planning failures and no scope violations.

## What changed

The candidate asked for everyday descriptions of the interaction and outcome and inferred source type from who reported the event. It also accepted empty rewrites and could resolve a shortened title from a unique full mention. The comparison measures these changes together.

The 72 earlier questions became development material. We reused their original rankings, counting the failed plan as a miss, and ran the candidate once. The [selector](../../scripts/studio/reference_questions.py) chose six distinct games per genre across six genres for the [new questions](../../eval/v04/reference/questions.tsv), excluding earlier test games. An AI author saw the intended statement, game, source type and requested style. Each planner received only the question and brief. We alternated which ran first, holding DeepSeek Flash, the 650-token planning limit, one permitted format retry, scope enforcement, SQL ranking and the base E5 index fixed.

## Results

Each numeric result counts questions. The last column counts designated records that fit the writer's evidence budget. The earlier baseline lacks this measurement.

| Set | Planner | First | Top five | Top ten | Failed plans | Reached writer |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Development, 72 | Original | 52 | 63 | 65 | 1 | Unavailable |
| Development, 72 | Candidate | 55 | 64 | 65 | 0 | 65 |
| Held out, 36 | Original | 27 | 32 | 32 | 0 | 32 |
| Held out, 36 | Candidate | 28 | 30 | 31 | 0 | 31 |

On the development set the candidate gained three top-five hits (`q15`, `q62`, `q69`) and lost two (`q44`, `q49`). On the held-out set, with 12 questions per style, original and candidate top-five counts were 10 and 11 for titles in the question, 12 and 11 for titles in the brief alone, and 10 and 8 for unnamed games. The [recorded searches](../../eval/v04/reference/runs.jsonl) show all four held-out changes.

- On `r08` the candidate found the *20 Small Mazes* announcement first. The original searched discussions.
- On `r03` and `r15` the candidate included reviews alongside discussions. The achievement account dropped out of the top ten and the recipe account moved from second to seventh.
- On `r31` both recognized *Check vs Mate*. The candidate restricted the search to player accounts and lost the original's first-ranked record.

Median held-out planner time was 626 ms for the original and 713 ms for the candidate, excluding retrieval and writing. The [score file](../../eval/v04/reference/summary.json) estimates CNY 0.1993 at peak rates for 144 new model requests. This excludes archived calls. The small, genre-grouped sample measures retrieval of a designated record. Other accounts can also answer an unnamed question. The [MCP follow-up](source-check.md) checks what reached the maker.

## Verify

The [checker](../../scripts/studio/reference_check.py) verifies the [seal](../../eval/v04/reference/seal.json), model and input digests, replays saved planner completions and recomputes scores and evidence windows from recorded ranks. The optional second command also repeats the new searches against the pinned base vector database with project feedback and updates disabled. Both commands reuse the original 72 baseline rankings and make no model requests.

```sh
uv run --offline --frozen python -m scripts.studio.reference_check
uv run --offline --frozen python -m scripts.studio.reference_check --database
```
