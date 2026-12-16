# Do alternative search hits help a designer?

The [registered audit](usefulness-plan.md) examines all twelve questions in the 72-question collection that omit a title. In one, the maker asked for an arcade example where dying lets play continue but closing the program erases progress. A reference to frequent death would not suffice. A direct example must cover that distinction.

We pooled both systems' first five results, including the effects of one failed plan. A separate assistant read 95 unique question and candidate combinations with no arm, rank or target key. It saw only the question, source channel, type, statement and limit. The reader found six direct examples, 30 partial analogies and 59 unrelated matches.

| Measure | Legacy | Scoped |
| --- | ---: | ---: |
| Questions with a direct example | 3/12 | 6/12 |
| Direct slots | 3/60 | 6/60 |
| Partial slots | 15/60 | 25/60 |
| Unrelated slots | 42/60 | 24/60 |
| Empty slots | 0/60 | 5/60 |
| Exact misses with a direct alternative | 0/9 | 0/6 |

The scoped search gained three questions with a direct example and lost none. Both searches failed six questions on this criterion. All five empty slots belong to the scoped search on question eight, where two attempts produced no valid plan. We scored them as misses.

The reader found no direct substitute when a designated target was missing. A partial match can still help a maker form a hypothesis if the answer names the missing condition. The questions were written from known targets, so they can favor exact matches. One assistant and twelve questions cannot tell us how other makers would judge a result.

Inspect the [judgments](../../eval/v04/usefulness/judgments.tsv) and [per-question results](../../eval/v04/usefulness/summary.json). Run `uv run --offline --frozen python -m scripts.studio.field.usefulness` to recreate the masked input and totals from the sealed rankings, records and judgments. This supplementary analysis changes no rankings.
