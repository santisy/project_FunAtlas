# Do a written rule and a player report describe the same operation?

This local audit is separate from the 216-question experiment. No new collection, generative API call or question authoring. We already know the size of the eligible pool, the outcomes of the earlier experiments and the existence of a few examples, including the Bonfire Peaks discussion in the pilot. Keep all titles, including any familiar ones. Do not use this as an independent maker test or as a measurement of human satisfaction. The earlier [change and player study](../../maker_workflows/change_pairs/method.md) considered announcements. Here the first source is a Wikipedia rule summary.

## Population and reading

Use every rule and player record in the cleared v0.5 research view. Omit announcements and store listings. Require one of each role in a title. The opening inventory counted 181 games, 413 rules, 1,678 player statements and 4,091 possible within-game pairs. These are statements. Neither documents nor players have been deduplicated into individuals. Never assume a shared version.

Order titles, rules and players by different fixed salted hashes. Show one game at a time as two unordered collections of the released English statements. Omit metadata, names as metadata, retrieval results, timestamps, previous labels and ranking features. Text may name a game or reveal its identity. For each rule read every player statement. List all positive or uncertain connections. An unlisted pair within a signed-off title is a negative. Each title must be signed off, including titles with only negatives. No row selection by a retrieval system.

* A means the account names the same concrete action or constraint and reports an experience with it, an observable failure, a response, a specific consequence or a judgment about that operation. A personal wishlist alone is insufficient. The relevant part of the rule must be explicit enough to match. A different version may still have the interaction.
* R means an explicit match to the same operation, but only a procedure, a tip, a proposed change without experience or other detail without a clear experience. Use R for the weaker of A and R.
* Q means a possible but ambiguous connection. Shared mode, location, object or topic alone is negative. A different action on a related object is negative unless the report actually discusses the target interaction.
* A and R describe correspondence only. The player can disagree with a rule or refer to an exception. No proof that the rule caused the report, that the editions overlap or that the claim is accurate in a given build.

Re-read every A, R and Q in shuffled single-pair form, interleaved with at most one previously unmarked pair per marked pair sampled from the same title. Also include one unmarked pair per all-negative title. No grades, titles or scores shown. Use the same alphabet with a dash for no match. A single Codex reader performs both passes and may remember the text. Treat any variation as diagnostic. No estimate of independent precision or recall. Use the intersection of A marks as the strict subset and the intersection of A or R as the broader subset. Keep every dissent. Unmarked cells do not become positive on a second reading. A pair is a navigation aid. Only individual statements are citable.

## Fixed ranking comparison

The question here is deliberately narrow. Starting with a known rule in a known game, can a search method put one matching player statement first? Use each complete rule statement as the query. The candidate universe is the set of allowed accounts for that game. Freeze the per-rule orders before the reading. Score on (i) every eligible rule, (ii) all rules with at least two possible choices, and (iii) only rules with a marked match as a conditional diagnostic. No comparison with cross-game retrieval or new maker prompts. Report both intersections. Measure first and first-three hits, number of returned entries, false first suggestions, abstentions, titles and theoretical uniform expectation with no replacement. Never use an annotation for ranking.

1. A fixed pseudorandom order within each game, keyed by rule. Also report the exact expected random hit count.
2. FTS5 BM25 on the released statements with the existing tokenizer, term filter and document statistics, restricted to those players at return time. No padding on misses.
3. E5 similarity of the rule query to the published statement vectors.
4. Reciprocal rank fusion of 2 and 3, equal weights, constant 60. Use within-candidate ranks.
5. As a low-cost index-time alternative, compare stored E5 passage vectors directly, without encoding the query.

Primary descriptive contrasts are the three alternatives to BM25 (3, 4 and 5) on the strict subset at one, among rules with at least two candidates, retaining rules with no match in the denominator. Report paired differences, 95% whole-game bootstrap intervals and sign tests with Holm adjustment on these three contrasts. Interpret the intervals as sensitivity to title composition. The tests are descriptive under clustering. No promotion threshold and no change to the default. A useful output even with poor first-hit coverage would be a finite, auditable library of the positive connections with the separate roles, dates, citations, uncertainty and withdrawal of either member preserved.

## Scope and controls

The same reader has seen other parts of the project. Separate ordering reduces obvious position cues but does not create independent reviewers. The underlying documents are outside this reading. Checks against their archived byte ranges establish identity, not semantic fidelity. Do not infer a missing connection for a game with no indexed account, suppress weak genres, promote the pair marks to published facts, or reuse these annotations to validate a later procedure. Keep hashes of both worksheets, method, labels and scores. Source identity is not secret after grading. Keep the first ranking exercise distinct from any later interface search over curated pairs.
