# Can a maker find the extra reviews?

On 25 questions written from newly added accounts, the [two updates](depth-round.md) put a directly relevant statement in the first three results for **24 questions**. The base library did so for none. This deliberately tests access to new material. Selecting the answer key from the additions favors the updated library.

## What counted as an answer

One AI assistant rated the shuffled union of the first three results from each edition, deduplicated per question. It saw the question, game and statement, with ranks, edition and target hidden. Of [112 judgments](../../eval/v04/depth-round/support.tsv), 24 directly supported the requested experience at the stated scope, 43 concerned a neighboring mechanic and 45 were unrelated. Any direct account could count. In this sample every direct match was the designated record.

| Questions | Count | Direct in first three, base | Direct in first three, updated | Updated target first | Top three | Top five | Top ten |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Named | 15 | 0 | 15 | 13 | 15 | 15 | 15 |
| Anonymous | 10 | 0 | 9 | 6 | 9 | 9 | 9 |
| Total | 25 | 0 | 24 | 19 | 24 | 24 | 24 |

**A useful match.** In `d07` the maker asked about two shop display errors without naming a game. The first result said rerolls felt expensive. The second, a newly added *Coffee Caravan* account, reported incorrect reroll prices and owned item counts. This gives a maker a concrete test for both displays against the underlying values. One report cannot establish a defect in the current build.

**A miss.** In `d02` the maker asked how many goals a player faced under a fixed play allowance and how difficulty changed. A *Word Play* account describes 12 increasingly difficult targets. It ranked 25th by vector similarity, missed the first 40 lexical results and fell outside the combined top ten. Neither edition supplied a direct answer in its first three.

## Search inputs and displacement

The [plan](depth-search-plan.md) fixed five games per additional genre. The [selector](../../scripts/studio/field/depth_questions.py) sampled distinct games by salted digest, two from the first batch and three from the second per genre. A separate assistant saw each game, English statement and naming instruction. The [questions](../../eval/v04/depth-round/questions.tsv) share no five-word sequence with their targets outside the title.

Each search used the exact question once with a Steam review filter. The literal title matcher restricted all 15 named searches to one game and left all 10 anonymous searches open. Retrieval received no separate title, genre or target key. Both editions used the same lexical and vector fusion and diversity selection, without a planner, hosted generation or project feedback.

For a displacement check we joined the brief and question from [36 earlier cases](../../eval/v04/reference/questions.tsv) and applied the same title matching with all source types eligible. The first five results changed membership in eight cases. Both editions still found the same 33 designated records in the first five, with no gains or losses. These controls favor established records. This local test measures neither the [planner](reference.md) nor generated answers. One assistant's ratings cannot establish player preference or typical success on future questions.

## Does a maker's MCP client get the same result?

A later check used the two updates in a dedicated PostgreSQL schema. A separate process running the design MCP server received 25 calls per search mode with the same question, a review filter and a limit of eight. The client passed each returned inspection request straight to `inspect_evidence`. Only the scoring code knew the designated record. This check uses the existing questions and was conducted after the local study.

| Search mode | Target first | First three | First eight |
| --- | ---: | ---: | ---: |
| Default, anchored | 19 | 24 | 24 |
| Semantic | 19 | 23 | 24 |

The [client log](../../eval/v04/depth-round/mcp.json) contains the ordered keys and digests for 50 searches and 50 inspections. All searches returned at least one result. Both modes missed `d02`. In semantic mode `d13` fell to sixth. A second process reproduced the search and inspection digests for all 50 queries. The default mode requires a lexical match and can use vector agreement to rank candidates. Semantic search uses the full query and can return a neighbor with no shared words. Neither sequence involved a live model call.

The [offline check](../../scripts/studio/field/depth_mcp.py) binds the queries to the saved log, recomputes the target positions and reconstructs the 318 returned inspection records, including repeats. It cannot verify the SQL order from the digests alone. To re-run both modes, follow the [combined index instructions](updates.md#use-the-two-historical-updates). With both environment variables still exported in that shell, run the following instead of starting the server manually.

```sh
out=$(mktemp -d)
uv run --offline --frozen python -m scripts.studio.field.depth_mcp --repeat "$out/mcp.json"
```

## Reproduce

The [checker](../../scripts/studio/field/depth_search.py) rebuilds the combined rankings, masked panels and [scores](../../eval/v04/depth-round/support.json) from the [saved component ranks](../../eval/v04/depth-round/search.json) and ratings.

```sh
uv run --offline --frozen python -m scripts.studio.field.depth_search
```

To repeat retrieval, use a local database with the pinned base vector edition, cached encoder and no installed child. The database run publishes the update inside a transaction, rolls it back and checks that the base pointer is restored and the child absent.

```sh
out=$(mktemp -d)
uv run --offline --frozen python -m scripts.studio.field.depth_search --database "$out/search.json" "$out/panels.json"
```
