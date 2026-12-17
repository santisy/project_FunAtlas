# A different retrieval architecture

Start from the earlier development bank only. Do not access the pending experiment's prompts, grades, outputs or target IDs. Never change the released edition or the main experiment. Build an alternative with independent code, freeze it before using it on a new query bank, and keep its choices visibly separate from the primary controlled test.

## Why try this?

Released statements average fewer than twenty words. Most describe one player in one moment. A sentence vector can express the general subject well while smoothing out a specific qualifying action. An exact lexical search can surface the qualifier but miss its paraphrases. A reciprocal rank can admit a source that appears in two moderate positions ahead of an extreme match in one channel. This is a motivation to try another representation, not evidence it will perform better.

[ColBERT](https://arxiv.org/abs/2004.12832) uses late interaction between contextualized tokens. We can test this operation on the installed multilingual E5 encoder without training or downloading a checkpoint. Use the same tokenizer, model, prefix and hidden states as the pooled vectors. Verify every recomputed pooled vector against the existing index. An E5 MaxSim result is specific to these features. It cannot establish a claim about a trained late-interaction model. Longer passages give maxima more opportunities. Check length shift and low-frequency tokens as potential sources of bias, as suggested by [Working Notes on Late Interaction Dynamics](https://arxiv.org/abs/2603.26259).

The [EMNLP Findings 2026 paper on when to decompose queries](https://aclanthology.org/2026.findings-emnlp.1644/) distinguishes candidate generation and reranking. Compare full-query first, clause-first, and a combination. A passage about one person must preserve all relevant conditions together. When explicitly looking for two people, score each part separately and give each a chance in the results. The [training-free memory retrieval preprint](https://arxiv.org/abs/2606.04194) motivates testing score fusion alongside rank fusion. Our items are statements, not conversation histories. No weight is fit on the open trial.

## Development evaluation

Use one unaltered release. Exhaustively compare all eligible reports in the requested game group. Use distinct sources, spans and normalized texts. Track top four, eight and 24, plus the total search space. An appearance somewhere in a long ranked list does not count as a practical hit. Evaluate retrieval before any model selection. Contrast these results separately with an agent reading up to 24 reports and deciding what to show.

Measure query planning and encoder time separately from pure search. Compare memory, build work, cold and warm latency. The clinical question here is whether a different representation is worth adding to a maker's tool. Success on old prompts is only diagnostic. Do not tune to a blind test or interpret known-target recall as design quality.
