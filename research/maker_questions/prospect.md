# Offline passage retrieval

This diagnostic asks whether a designer's question can retrieve useful passages
directly from the existing Steam review sample. A retrieval hit is a lead for
independent review. It does not establish that a mechanic works or that any
reaction is common.

Run from the repository root with the private archive in `.cache/v04/casual-steam`.
The first command creates fresh per-genre indexes. The second runs the comparison
and verifies any existing output byte for byte.

```sh
.venv/bin/python -m research.maker_questions.prospect index
.venv/bin/python -m research.maker_questions.prospect study
```

For a new question, run `search` against one existing genre index. The optional
`--phrase` can be repeated. This command does not load the study questions or
generate phrases. It prints a lead count and the private output path.

```sh
.venv/bin/python -m research.maker_questions.prospect search puzzle 'How did players react to rotating the board?' --phrase 'rotate tiles'
```

## Comparison

* Use the archived cutoff and per-game genre assignments in
  `eval/v04/field/by-game.tsv`. Check review totals after capture deduplication.
  Keep unedited English reviews and every contiguous one- or two-sentence
  passage accepted by the existing safety filter. Overlapping passages compete.
* **Question** uses only the public question. **Expanded** adds all stored
  `response.searches` for its `update` request. Both routes normalize text,
  remove the existing `STOP` and `GENERIC` terms, and join distinct words of
  at least three characters with OR. SQLite FTS5 applies Porter stemming.
* Within a genre, rank matching passages by SQLite BM25. Break ties by
  increasing app number, capture order and passage order. Take the first
  passage from each of the first three distinct reviews per route. A review
  is identified by app number and the SHA-256 digest of its body.
* Pool exact duplicate excerpts within each question. Order them by a hash
  of panel number and text. Add the private grading criterion only after
  ranking. Keep the first question of each four-question group exploratory
  and report the remaining 15 separately.

Keep all SQLite files and the masked `panels.json` inside the owner-only
`.cache/v04/maker-study/prospect01` directory. Give a grader only the masked
panels. The separate `prospect.json` maps slots to ranks and source digests
with zero-based, end-exclusive UTF-8 byte offsets. The comparison makes no
network requests and does not update the serving collection.
