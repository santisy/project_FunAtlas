# Can a maker find a player who actually tried it?

We asked the same 20 questions twice, once with the original v0.4 library and once after two updates added 737 Steam reviews. **In each edition, one answer had full support and 12 had partial support.** All 40 answers included citations. A citation could describe a similar mechanic and still miss what the player experienced.

An independent AI wrote [20 requests and acceptance criteria](briefs.tsv) without seeing the library. Each asked for a player account about a design decision, with no game title. The [protocol](protocol.md), question file, collection code, scoring and [input checksums](seal.json) were [committed before the first response](https://github.com/santisy/project_FunAtlas/commit/a85d0d6bb625d98f2f1a97087d383e1b66621bf4). All calls used [FunAtlas v0.4](https://github.com/santisy/project_FunAtlas/commit/272e7cc2fab526059f40e4527e7752f48c3db913) and the same hosted DeepSeek Flash deployment. Each edition ran in its own stdio MCP process. Every request began a new project. The acceptance criteria stayed outside model inputs.

The [earlier targeted exercise](https://github.com/santisy/project_FunAtlas/blob/272e7cc2fab526059f40e4527e7752f48c3db913/docs/v04/depth-answers.md) drew 25 questions from the added reviews. It found 23 complete updated answers. The two sets differ in their origin, detail, title cues and filters. Neither estimates population accuracy. The 20 new questions deliberately require evidence of specific experiences. They cannot tell us whether consulting the service improves a game or makes play more enjoyable.

## What the writer saw

A blinded AI read [40 answers](answers.tsv) in random left and right order. Another read [220 question and record combinations](sources.tsv), without the answers or rankings. Both used the written criteria. The 220 combinations pair those same 20 questions with candidate records. Each table row counts how many questions had at least one match. The middle column includes the direct matches. The first five rows use the updated library. The last row gives the original answer score. A grounded partial answer can be valuable for generating hypotheses, but it cannot establish the full experience requested.

| Stage | Direct | Direct or partial | Out of |
| --- | ---: | ---: | ---: |
| Default search, first three | 2 | 14 | 20 |
| Semantic search, first three | 1 | 10 | 20 |
| Final writer input, up to ten | 3 | 16 | 20 |
| Updated citations | 2 | 16 | 20 |
| Updated answer supported by visible citation text | 1 | 13 | 20 |
| Original answer supported by visible citation text | 1 | 13 | 20 |

For example, the [first request (`m01`)](briefs.tsv) asked about undo.

> “I am deciding whether to allow unlimited undo. Can you find a real account from any puzzle game of how a player felt about experimenting when they could take back as many moves as they liked?”

The writer saw a directly relevant review but cited **unlimited moves**. Having no move limit tells us little about whether a player felt free to experiment because they could **undo** a move.

In `m03` the source reviewer credited a description of skipping a level. The answer reviewer required evidence that the puzzle remained unsolved. The writer also flagged this gap. In `m13` both answers cited a *Positron* player who linked fast restarts and responsive controls with repeated attempts. All ten questions with an added situational constraint missed the full criterion.

Of the 19 updated responses graded partial or none, 14 named a missing detail or indicated that the requested example was absent from the supplied evidence. The original count was 16. Four updated answers and two original answers exceeded what the reviewer could verify from the visible citation text. The writer saw more fields than the reviewer. Two flags in the updated group concern metadata. The management tag in `m06` reflects the catalog assignment, and the positive appraisal in `m09` appears in the structured record. Neither supplies the missing experience. Other flags concern inferred choice in `m02` and whether the active player was also the reviewer in `m20`. The offline page exposes the hidden fields after grading.

Read [the complete score](summary.json) and [the archived calls](turns.jsonl). A single judgment per item can be wrong. A single generation on each side mixes data effects with model variation. Weak evidence in a particular result window cannot establish absence from the larger collection.

## Following a missed question back to Steam

This exploratory follow-up sits outside the registered score. It used the same collection cutoff. No new Steam pages were fetched.

1. For the first question in each group, a coding assistant wrote a small [set of English cues](trace.py) before decoding the paired answers. The search scanned 271,787 unchanged English reviews from 437,638 reviews across the five groups. It kept the highest-scoring eligible, contiguous one- or two-sentence window per document, breaking ties across documents by a stable hash. These hand-selected terms favor the requested mechanisms.
2. A new AI assessor saw the [criteria](briefs.tsv) and 12 candidate windows per question. Its [readings](followup/readings.tsv) treated 11 of 60 as direct examples. Six were about unlimited undo and five about restarting. Four came from previously unsampled reviews. Six came from a different passage of a sampled review. One exact window had already been checked, so its earlier decision stood. The [source trace](followup/trace.json) identifies review text digests and byte spans. Raw review text stays private.
3. The 10 new passages went through the original extraction, consistency, admission and precision checks. Four reached [independent proposal review](followup/review.tsv). All four passed. The [optional update](followup/update.json) contains short attributed observations. One preserves an undo rule without retaining the original reaction. A passage can lose useful detail even after surviving screening.
4. We reproduced all 20 original writer windows from the original phrases and filters. We added the four records in a rolled-back PostgreSQL transaction. Only the windows for `m01` and `m13` changed. The new *Qbik* and *Hazard Pay* records ranked first and fifth for `m01`. The two new arcade records did not reach the top ten for `m13`. Its ordered list changed elsewhere. The [retrieval log](followup/retrieval.json) records both affected questions and the restored parent.
5. For each changed window we sent three pairs of fresh requests to the unchanged factual writer. The original input hashes matched the original MCP receipts. With the earlier evidence, all three undo replies cited unlimited moves in *Me resbala!*. With the four extra records, all three cited *Qbik* and reported that unlimited undo encouraged experimentation. All six retry replies cited *Positron*. The [twelve responses](followup/writer.jsonl) repeat only the writing stage. Search terms and question were held fixed. This is a demonstration of a targeted repair. The repair has no independent generalization score.

The original consultation comparison made 136 provider calls, estimated at CNY 0.1711 for the local off-peak window. Its [receipt summary](summary.json) reports CNY 0.3423 at peak rates. The [four-record follow-up](followup/summary.json) used 49 calls at an estimated CNY 0.0300. Repeating the answer step used 12 calls at CNY 0.0098. All amounts are local estimates and already included in development usage. They exclude the writing and grading assistants.

## Can we find missed passages without custom search terms?

In a separate [local experiment](prospect.md) we indexed 1,228,768 overlapping passages from 190,800 unedited English reviews that passed the existing window filters. We compared the maker's wording with the same wording plus the search phrases already returned by FunAtlas. A fresh AI reader graded [102 distinct question and passage pairs](prospect.tsv) pooled from 120 top-three results. It saw neither the rankings nor the retrieval method. No new model request was needed for retrieval.

| Questions | Question alone | With search phrases | Found by either route |
| --- | ---: | ---: | ---: |
| Five explored above | 0 of 5 | 2 of 5 | 2 of 5 |
| Other fifteen | 2 of 15 | 1 of 15 | 2 of 15 |
| All direct matches | 2 of 20 | 3 of 20 | 4 of 20 |

The extra terms helped with undo and immediate retry. The original wording alone found an account about waiting after elimination. Both routes found the same review of conflicting personal and cooperative goals, with overlapping excerpts. The combined result has a larger reading budget. The [score](prospect-score.json) measures discovery of leads. Each candidate still needs source and field checks before admission.

The six direct excerpts came from five documents. In all five, the [previously selected passage](prospect-offsets.json) was disjoint from the new match. This supports revisiting different parts of a long review. It does not measure how often the original sampler misses useful information. The first five requests overlap the targeted follow-up. This study keeps those results separate.

## Verify the results offline

From the repository root with the frozen dependencies installed, run the following. These commands use neither the raw reviews nor a model key. The checks reconstruct the MCP request digests, source scope, citations, review chain, rankings recorded for the new keys and inputs to the follow-up writer. They cannot independently authenticate the provider or reconstruct the original private review text. Generate a new output file each time.

```sh
uv run --offline --frozen pytest -q research/maker_questions
uv run --offline --frozen python -m research.maker_questions.score
uv run --offline --frozen python -m research.maker_questions.recover
uv run --offline --frozen python -m research.maker_questions.probe
uv run --offline --frozen python -m research.maker_questions.rewrite
uv run --offline --frozen python -m research.maker_questions.prospect_score
uv run --offline --frozen python -m research.maker_questions.reader maker-study.html
uv run --offline --frozen python -m research.maker_questions.coverage coverage.csv
```

The coverage CSV joins the 7,300 titles to the edition used for the 20-question comparison. Inputs count sampled records. Player notes count retained observations. Review documents count distinct Steam text digests within a title. Topics count their union. The target requires ten such texts across at least three design topics. It rose from 245 to 336 games. Of 4,099 games with player evidence, 1,975 had a single observation. In 481 games at least one record had separate condition and response fields. The optional four-record experiment is excluded from the CSV.

### Try the optional repair

The following command verifies the historical chain in a fresh directory and prints coverage for the child. Approval checks all three updates against the frozen project and requires the expected final SHA-256. It preserves the original cutoffs and leaves the serving database alone. The optional four-record edition has 16,228 searchable records, including 14,057 player accounts.

```sh
archive=$(mktemp -d)/history
child=25cb8a5c628580265c5b4da28390d3e09bcdc66bdcc2bcb625527788da62341e
uv run --offline --frozen python -m research.maker_questions.recover \
  --archive "$archive" --expected "$child"
FUNATLAS_UPDATE="$archive/$child.json" \
  uv run --offline --frozen funatlas-studio --expanded stats --by-genre
```

For a database repeat, start with the [two-update vector index](https://github.com/santisy/project_FunAtlas/blob/272e7cc2fab526059f40e4527e7752f48c3db913/docs/v04/updates.md#use-the-two-historical-updates). Set `FUNATLAS_SCHEMA` to that schema. Run `uv run --offline --frozen python -m research.maker_questions.probe --database fresh-retrieval.json`. It checks the old result lists before computing new ones. The transaction is rolled back. An existing four-record index in that schema causes the check to stop.

### Repeating the consultation study

Use separate installed base and two-update schemas, a service key and a new directory. The default verification commands above never run the paid steps. Use [the registered protocol](protocol.md) for grading. The consultation log includes the seed and must stay hidden until both sets of ratings are sealed. The readers receive only their own JSON panel. Do not send model inputs containing private production materials.

```sh
# Replace the second schema and archive path with the approved local installation.
run=$(mktemp -d)
uv run --offline --frozen python -m research.maker_questions.run --seal "$run/record"
# The next command sends real, metered requests.
uv run --offline --frozen python -m research.maker_questions.run --live "$run/record" \
  --schema "$child_schema" --update "$approved_two_step_update"
uv run --offline --frozen python -m research.maker_questions.score \
  --root "$run/record" --mask "$run/panels"
# After independent review, put answers.tsv and sources.tsv in "$run/record".
uv run --offline --frozen python -m research.maker_questions.score \
  --root "$run/record" --write
```

This release includes hashed selection records, public paraphrases, writer calls, metering and judgments. The private Steam capture, provider keys, review bodies, local SQL index and player votes stay outside the repository.
