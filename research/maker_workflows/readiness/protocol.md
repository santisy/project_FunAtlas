# Does a reader know it has an example?

This question concerns one exchange with an AI game maker. The reader has a pair of promising reports. Can it tell the maker to rely on them for the requested experience? A failed check can trigger another question or a bounded analogy. It never deletes a report or converts a miss into a correct answer.

## Motivation

[Evidence gaps before generation](https://arxiv.org/abs/2609.37469) separates retrieval relevance from evidentiary sufficiency. [Claim-anchored attribution](https://arxiv.org/abs/2606.23989) motivates retaining links when combining sources. [ConflictScore](https://arxiv.org/abs/2606.26437) motivates keeping opposing accounts distinct. [A December 2026 verification benchmark](https://arxiv.org/abs/2612.14537) makes the risk of citing a real yet unsuitable source especially concrete. These four studies are 2026 preprints on other tasks. [TRACE, EMNLP 2026](https://aclanthology.org/2026.emnlp-main.968/) motivates separating the conditions of a claim and its joins. [Lifecycle faithfulness, GroundLM 2026](https://aclanthology.org/2026.groundlm-1.18/) motivates recording the edition of a claim. No approach here certifies the played version of a game.

## Freeze

Bind this plan and analysis before the initial read of the four client options and before seeing primary scores. These are the same 444 questions as the reading experiment. 300 requests come from authors who never saw the player library. Another 144 questions were built around specific reports. Keep the groups separate. A pair here means exactly the first two reports a reader selected for a question. For a single experience, one report must suffice alone. The other report can provide an alternative. A contrast requires two accounts. The decision rules never use the known task type, target identities or scores.

Use independent anonymous assessments of each distinct pair selected by M24, M96 or C96. The same pair from different methods gets one assessment per side. Shuffle the reports independently for each side, mixing all question types and methods. Neither verifier sees the rationale, confidence, other options, grade, route, plan, retrieval score, citation identifiers or original answer. A prefix is accepted only by both assessments. Invalid selections contribute zero. The benchmark asks about two upstream choices in isolation. The subsequent writer sees eight reports and may choose a different pair. Report that difference separately.

## Three alternatives for the handoff

1. Expose the first pair from M96 with the reader's assessment whenever it was valid. Flag as ready only if that reader answered 2.
2. As above, with an additional check that both records appear among the eight picked independently by C96 and that C96 marked its own pair ready.
3. As above, requiring the very same two choices at the top of both lists, ignoring order, with both marked ready.

Compare each against presenting every valid M96 prefix as ready. Also present ungated and single-reader results for M24 and C96. Always show the count of requests, valid prefixes, accepted prefixes, ready signals, accepted signals, unconfirmed signals and potential misses. Report both assessors and disagreement. An unconfirmed signal could be an assessor miss. A non-ready result is never proof of absence. Break out natural personal and contrast cases, report all six genres and sensitivity to each author. Never combine positive controls with natural questions. No question or measured confidence may enter another query.

This is an exploratory risk and coverage screen. The reporting limits are an engineering choice set here, without reference to grades. A candidate for an explicit readiness cue must retain at least 80 percent of accepted M96 prefixes on the natural set, have at least 30 natural signals, and have at least 90 percent accepted among signals. Require a lower 95 percent author-bootstrap precision of 80 percent and no leave-one-author-out recall below 75 percent. Resample whole author contexts 10,000 times, treating undefined precision draws as zero and undefined recall as insufficient data. Retain a complete table even if nothing passes. Never enable automatic assertion of a fact based on this diagnostic alone. It cannot demonstrate a causal improvement in subsequent answers. Family-correlated assessments, simultaneous reading costs and lack of human adjudication limit interpretation.
