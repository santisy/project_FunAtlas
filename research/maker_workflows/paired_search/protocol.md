# A change and a player report about one interaction

## Motivation

A designer can ask about a precedent, one player's reaction to a mechanic, and a test to conduct in a different project. In a conventional evidence search these pieces often come from different games or refer to unrelated systems within a game. A review publication date cannot tell us the played version. An abstention can be correct even when many documents match the topic.

[SemJoin](https://arxiv.org/abs/2606.29532) and [Uber-Join](https://arxiv.org/abs/2610.25178) study the expense of semantic matching across pairs. Both are 2026 preprints. The exact game identifier allows an exhaustive, bounded product here. [RELOOP](https://aclanthology.org/2026.findings-emnlp.1736/) tests heterogeneous retrieval. [HEAR-RAG](https://aclanthology.org/2026.emnlp-main.2210/) considers dependencies among evidence. [Controlled diagnostics for evidence aggregation](https://aclanthology.org/2026.findings-emnlp.747/) motivates scoring claims separately from the number of returned records. The methods below are local alternatives inspired by these problems. They do not reproduce those algorithms or assume their performance transfers.

## Commitment

This is an independent challenge on the existing snapshot. Freeze the code, parent relation-construction protocol, player and announcement vectors, prompts, comparisons and thresholds before writing the new questions or reading any link assessment. No new crawl, tags from test questions, learned parameters, editorial answers or selected gold cases. The searchable labels depend only on two assessments of the operation, made without the new questions. Never use the subsequent quality audit to train or edit them. The experimental arms run regardless of the audit result. Serving tags requires a separate passing audit.

Twenty-five isolated authors supply twelve natural questions each. Every author receives each of six genre descriptions twice. One task seeks a developer change and an account describing the same operation in one title. The other also seeks a small intervention and an observable test. Authors decide which operations to ask about without seeing data, protocols or example answers. Keep all 300 questions, including requests that prove difficult or have no relevant case. Reuse the parent word trigram and exact overlap check within this sample and against the 630 legacy prompts and the pre-existing main trial. Report a sensitivity analysis with all affected differences set to zero.

## Search and blind writing

Scope by genre. Start from the entire same-title product in that genre. Use one complete request with no focus prompt. Within each channel separately, standardize BM25 and exact pooled passage similarities and standardize their sum. Use the question encoder and indexed complete paraphrases. Compute affinity as the cosine of two passage vectors, standardized over same-title combinations in scope. Sort ties by the two keys. Suppress second choices from the same title. A packet contains up to four pairs. Show the full two statements with their roles, in a seeded permutation that does not depend on rank. Never show tags, ranks, source keys, predicted relevance, method, dates or title metadata to the writer. No claim about response to a patch can be established merely by publication order.

| Code | Candidate ranking |
|---|---|
| I | Sum the two channel scores over all same-title pairs. This keeps the strongest independent match from each role within a game. |
| J | Add affinity to I before choosing pairs. |
| S | Use J restricted to two explicit judgments of a shared operation. Unfilled seats stay empty. |
| M | Reserve the first two seats for S. Fill the remaining seats in J order from previously unseen games. |

One packet per distinct visible set and question. Reuse identical inputs across arms. Every context sees each request at most once. Randomly mix distinct arms across packets. Each answer may cite one pair. It must keep the developer claim, individual observation and any suggestion distinguishable. No source from another pair may establish an asserted connection. Use two more independent masked reviews for each answer. Show only the question, submitted answer, citation basis and single cited pair. Record differences between judgments, flags and short auditable reasons. An empty answer or omission of the citation cannot earn evidence credit.

## Decision rule

A complete answer requires independent agreement on a relevant adjustment and specific player account of that very interaction, all material conditions, any requested transfer and a check. Either reader identifying an unsupported claim vetoes both complete and useful credit. Without such a flag, partial credit still requires both readers to identify a substantive supported contribution. Report the absolute question counts, paired gains, losses and unresolved outcomes and a 95% percentile interval from 10,000 author-block resamples. Use exact two-sided sign tests with Holm adjustment over M versus J and M versus I for completeness. To recommend M as an optional search order require at least 30 net additional complete answers in 300 on **both** comparisons, each adjusted p below .05 and lower interval endpoint above zero. Also require at most 15 flagged answers, at most six additional flags relative to each comparator, and a passing construction audit. S versus J and J versus I, per-genre and per-task results, partial credit, costs, coverage and agreement are exploratory. No improvement in the earlier player-only trial can be claimed from this experiment.

The grade checks the English release statements. It cannot verify the original player, prove that an update caused a reaction, or measure enjoyment. Contexts share a model family and automated assessments can share biases. This protocol spends extra offline classification effort for S and M. It tests equal display ceilings. The costs of preparing relation judgments remain separate.
