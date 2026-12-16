# Do additional reviews improve the answer a maker receives?

**The optional update produced 23 fully supported answers on 25 questions written from the added reviews.** The base library produced six partial answers and no complete ones. This is a targeted coverage check. The questions favor the update by design.

## What the comparison measures

The [local search test](depth-search.md) rated individual review statements. This [registered follow-up](depth-answers-plan.md) checks what a maker receives after planning, retrieval and writing. Each [question](../../eval/v04/depth-round/questions.tsv) has a designated record among the [737 additions](depth-round.md).

The [client](../../scripts/studio/field/depth_answers.py) used two independent stdio MCP servers on the pinned base and combined vector indexes. It alternated which edition answered first. Each `consult_design` call sent only the original question, `channel="review"` and `new_project=true`. The ordinary DeepSeek Flash service could infer titles or genres and request another search. Every cited set went back to the same server through `inspect_evidence`. No project feedback, external title, genre, evidence key or prior turn entered the request.

One independent AI assistant [rated the replies](../../eval/v04/depth-answers/judgments.tsv) in randomized pairs. It saw the question, answer, clarification and cited statements with games, versions and limitations. We hid edition, record keys, search history, receipts and the target. A pass required a direct answer to every requested part, support for every factual assertion at the stated scope and at least one inspected citation. Any matching account could qualify. No alternative account alone passed.

## Where answers gained and fell short

| Questions | Base passes | Updated target in first writer | Updated target cited | Updated direct answers | Updated passes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Named, 15 | 0 | 15 | 15 | 15 | 14 |
| Anonymous, 10 | 0 | 9 | 9 | 9 | 9 |
| All, 25 | 0 | 24 | 24 | 24 | 23 |

The [paired results](../../eval/v04/depth-answers/summary.json) show 23 gains and no losses. All 24 updated targets reaching the first writer appeared in its citations and remained in the selected evidence and delivered explanation. On the base, 19 answers triggered a follow-up check. Twelve searches found no new records and seven new drafts left the initial response in place.

- **What changed for a maker.** In `d11` the base gave separate *Digseum* accounts of idle achievements and manual digging. The update added a player who found the game satisfying despite extensive mouse use and little idle play. The answer kept that reaction separate from another player's experience earning achievements while idle.
- **Retrieval miss.** Both planners treated `d02` as a design request. The *Word Play* review about 12 increasingly difficult goals under a play limit missed the updated writer's window. The reply also ruled out two other games as the maker's mode without knowing its identity.
- **Claim beyond the citation.** In `d10` the updated answer inferred lost progress from a *Gas Station Simulator* player's report of crashes without automatic saving. The cited review leaves actual loss unresolved. This reply answered the question directly and failed grounding.

The reader also flagged the base `d02` statement about having no prior recommendation. The session reset confirms that detail, which the reader could not see. We retained the rating. The reply still lacked a goal count and difficulty progression. One generation per side and one reader cannot estimate typical answer quality or isolate the contribution of planning, retrieval and writing. No games were built or played in this check.

## Cost and verification

All 50 consultations completed. We inspected 44 citation sets containing 57 references. The 126 model calls included 50 planning, 57 writing and 19 search refinement calls. Of 132,429 input tokens, 44,288 were cache hits. The model produced 12,161 output tokens. The estimated cost at peak rates was CNY 0.275 for the full comparison. Median summed provider time was 1.88 seconds per consultation, excluding local search and transport.

From the repository root, with dependencies installed, run the [offline verifier](../../scripts/studio/field/depth_answers_score.py).

```sh
uv run --offline --frozen python -m scripts.studio.field.depth_answers_score
uv run --offline --frozen pytest -q tests/studio/test_v4_depth_answers.py
```

The verifier reconstructs both packs, checks the [seal](../../eval/v04/depth-answers/seal.json), replays the [turns](../../eval/v04/depth-answers/turns.jsonl) against their expected editions and verifies request hashes, source filters, citation text and inspection digests. It regenerates the masked panel order and joins the ratings to the questions. This checks consistency of the saved records. It cannot independently authenticate a discarded draft, certify the original Steam review or predict a fresh generation.
