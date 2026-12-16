# Which disagreements tell a game maker something?

Registered on 2026-12-15 at 20:55 UTC before matching the release candidate. A partial count of the input pools was available. We had seen no proposed links from the final comparison run. This study cannot change the pairs in the release.

## Question

When a player likes an interaction, another player might object to that very same decision. A different feature in the same game can trigger a similar complaint. Given the same pool of positive and negative accounts, how often does a proposed pair actually identify opposite reactions to a common design choice?

## Fixed inputs

Use every batch in `eval/v04/field/comparisons.jsonl`. Reproduce the batches from [the existing proposal code](../../scripts/studio/field/contrasts.py), SHA-256 `ae4a20eecd169872c49b3def61ffe3f37406b2ca5200d4300a530a558fa38c50`. A pool contains up to four positive statements with up to 17 negative candidates. Both sides share a game, source channel and early access status. For discussions they also share a thread. Candidate selection already uses lexical overlap and topics. The positive and negative labels concern the interaction in each paraphrase. A positive Steam recommendation alone does not qualify.

For each positive statement consider all the negative statements in its batch. A singleton pool offers no ranking choice. Keep those pools and report their count. Order ties by ascending SHA-256 of UTF-8 `funatlas-contrast-1/order/` followed by the positive key, a slash and the negative key. Break a remaining tie by the two keys.

## Three selection policies

1. **Words.** Rank by Jaccard similarity between sets of statement words. Use [the existing tokenizer](../../src/funatlas/studio/perspectives.py) and remove `GENERIC` from the proposal code. Empty unions score zero.
2. **Vectors.** Rank by cosine similarity between two statements. Use [multilingual E5 small](https://huggingface.co/intfloat/multilingual-e5-small) with the symmetric query prefix on both statements, the project's pinned quantized ONNX weights and the [single-input encoder](../../src/funatlas/embedding.py). Round similarities to six decimal places before ordering. This local encoder only supplies a retrieval score.
3. **Two Flash checks.** Use the proposed pairs confirmed by the second model request. Use the shortlist before editorial review and before excluding reused records. Flash sees the title and can compare all statements in a batch, and can return no pair. Its application checks also require a valid subject. The two similarity rankings always choose a candidate when given an anchor.

## Comparisons

**Primary, same starting player.** Let K be the smaller of 40 and the number of different games with at least one confirmed pair. Take the first pair for each game in the tie order, keeping the first K games. The model supplies no probability ordering. Give both other methods the identical positive key and its entire negative pool. Compare passes over K, disagreements by method, overlaps in the selected pairs and the subset with more than one possible negative. Report how many games and positive keys were originally eligible and how often the model proposed nothing confirmed.

**Secondary, same reading budget.** Let each similarity method independently choose its K highest-scoring pairs from the entire pool, at most one pair per game. Compare with the same K model pairs. Count overlap across titles and pairs. This lets a ranker focus on strong matches outside the games with confirmed proposals. Equal reading budgets do not imply equal generation costs. The results concern only the reviewed top lists. Unreviewed pairs are unknown, so recall across all eligible pairs is unavailable.

## Assessment

After the retrieval questions and editorial decisions are sealed, collapse duplicates across all lists. Shuffle by SHA-256 of `funatlas-contrast-1/mask/` followed by the two keys separated by a slash. Reverse the display order when the first digest byte is odd. Supply only opaque IDs and the two released English statements. Hide game names outside the statements, keys, labels, method, score, subject and editorial decisions. An assistant who has no access to this run's pair selections assesses each distinct pair once. An account or phrase can recur. An assessor may recognize an earlier individual account. This study has no human labels.

A pass requires both accounts to identify the same controllable interaction, rule or constraint and give genuinely opposed evaluations of that feature or its consequence. Accept an explicit trade-off or opposite perceptions. Reject different features, incompatible circumstances, missing appraisal or uncertainty. Name the common operation or mismatch in a short English rationale. A broad theme alone, such as pacing or variety, is insufficient. Use only the two statements. This assesses their usefulness together. It cannot re-establish source fidelity, a shared game version, a player's identity or a causal effect on enjoyment.

Freeze the masked input and ordered score file before assessment. Preserve every judgment and report failures regardless of method. Reuse each judgment across all appearances. Keep the released contrast index unchanged. Its separate editorial step also assesses the model's proposed label and can withhold an otherwise useful pair.
