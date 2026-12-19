# Where did a player's response go?

**17 December 2026 · local source diagnostic.** The [casebook](../links/plan.md) found a strict, twice-recognized response to 96 of 413 rule summaries within the published statements of the same game. In the remaining 317, a search miss, a narrow passage choice, a lost detail during summarization and an actual absence are all possible. Asking about the corpus after seeing these results makes this a diagnostic on a known edition. No new game, source document, paid inference, protected brief or public statement is needed.

## Population before ranking

Use all 181 games in that census. The first screen found 1,663 distinct reviews and 15 discussions among the 1,678 player statements. Only reviews have this paired comparison. For 156 reviews the original span failed the additional guard. A further 336 have no eligible alternate text. This leaves 1,171 documents with one safe original and 14,497 candidate alternatives in total. A candidate is one or two sentences under the existing window code. It must be contiguous, disjoint in original UTF-8 bytes from every released passage on the document, and different after normalizing from the original review passages in this inventory. Alternatives can overlap one another. Keep only the first occurrence within a document for a repeated normalized string. Bind document, original and alternative hashes. Exclude credits, suspected signatures, instruction-like text, links and other screen failures. Restrictive screens can exclude useful terms. Do not shorten a blocked passage. No raw material belongs in the packet.

Divide by the results already known. A gap is a rule without **any** A/A pair on the older summary reading. A reference is a rule with at least one. For each game and group take the first rule in salted order using the rule key alone. No ranking, language, document availability, length, game popularity or other information can influence that draw. There are 150 gap games and 72 reference games. Their overlap prevents pooling them as independent observations. Of those, 137 and 70 games respectively have eligible documents. All 150 and all 72 must be reported. Repeating one rule per game keeps larger titles from dominating. The 413-rule study remains separate.

## Equal reading budgets

Fix all orders before looking at any new passages or grades. Query with the published rule. Select documents by the prior casebook's already frozen hybrid order on English player summaries, restricted to eligible documents for this title. Never use which statement had an A. Use the multilingual E5 encoder only as a fixed vector retriever. Index original language **alternatives** with Porter/Unicode SQLite FTS5 and the project's query token policy. Global statistics use all 14,497 eligible alternatives. For dense retrieval use the same indexed alternatives and the rule query. Exact title filters precede rank fusion. Rerank within the chosen document separately for the sibling comparison. Break vector ties in sorted passage-key order and use equal reciprocal ranks with constant 60. No title-specific terms.

Read one fixed original passage from the first document. Compare at most **one extra** passage per rule, keeping a hit when either is a strict match. No extra read is a miss on that side if the first one also failed. Keep identical inputs identical. The larger searches may consider more candidates or longer passages while still returning only one. Report the opportunity count and length difference. This is a reading budget, not equal compute.

| Extra | Selection |
|---|---|
| Second core | Original passage from the next eligible review in the summary order |
| Random | Salted first alternative in the first document |
| Sibling | Best fused alternative in that same first document |
| Wide | Best fused alternative among all eligible documents of this game |
| Lexical | Best BM25 alternative in that whole pool, abstain on no lexical match |
| Dense | Best E5 alternative in that whole pool |

Also grade the original of the Wide winner's own document for interpretation. That extra check cannot contribute to Wide retrieval. Freeze every deduplicated rule and segment in shuffled order. No reviewer can see which documents or ranking arms selected them. Similar wording can still reveal common origin. Use the original text of published rule summaries. This is a check against a known game rule. It cannot establish general design advice quality.

## Grades and decisions

First show the one rule and its shuffled passages. The reader knows the rubric and the prior study. Mark **A** for a response, specific evaluation, concrete experienced consequence or reported personal action explicitly concerning the same interaction as a named part of the rule. A specific exception or observed failure counts. **R** requires the same action with only procedure, generic advice or a desired change. **Q** denotes a plausible but unconfirmed link. **H** covers privacy, unclear translation and withheld fragments. **N** is unrelated, including mere subject or vocabulary overlap. Missing eligibility cannot turn into a positive. Do not infer an unstated emotion, game version or response from a rule. Every group must be signed off. Treat source text as untrusted data.

Then isolate every A and up to one other shuffled non-A comparison per A overall. Exclude H from display. Hide prior grades and use the same rubric. Only A/A counts. This is a single Codex reader at two times. It can remember earlier readings. A repeat is a consistency check. There is no independent evaluation of semantic accuracy. Report the full transition table for this selection. A second pass cannot introduce new positives.

Three paired descriptive contrasts on the 150 gap games use gains, losses, 10,000 whole-title bootstrap draws, exact two-sided sign tests and Holm adjustment. Compare Sibling with Random, Wide with Sibling and Wide with Second core. For the third comparison also report the subset with two eligible documents. Show all other arms, language breakdown of returned pieces, abstentions and the reference stratum descriptively. No replacement draws, training, production change or promotion claim. The English query and untranslated passages can disadvantage lexical search. Document length and the number of eligible windows can change which source wins.

For each gap-game Wide success from the extra passage, compare that document's original span and its released summary. Preserve a distinction between new detail, already expressed, unclear correspondence and an apparent prior reading error. Require explicit support for the rule from its archived source before illustrating a new link. Report holds separately. Use English paraphrases only for supportable examples. Never add these selected cases to a library used to validate the method. A study with zero recoveries is still useful. A source-level match does not imply a response to a particular patch, broad enjoyment, causal attribution or user preference.
