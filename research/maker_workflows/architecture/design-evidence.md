# Evidence behind the engineering decisions

This reading log distinguishes design ideas, reproductions and decisions about FunAtlas. It was started on 17 December 2026. The papers motivate tests. Their benchmark results are not estimates of what will happen on player observations.

## Search, reading, and planning

| Source | What matters for a game maker | What can fail in this experiment |
| --- | --- | --- |
| [AgenticRAG, May 2026 preprint](https://arxiv.org/abs/2605.05538) | The agent can search again, find a term and open a different passage. Compare a second query determined in advance with one written after seeing gaps in the first set. | The initial interpretation can become self-reinforcing. An adaptive second query may describe an analogy instead of the requested mechanism. A two-pass comparison does not reproduce an unrestricted agent. |
| [Is Grep All You Need?, May 2026 preprint](https://arxiv.org/abs/2605.15184) | The surrounding agent, level of distraction and delivery format matter for comparing literal search with vectors. Include a literal search tool and control which records the writer actually sees. | More retrieved context changes the treatment. Keep expansions, inspection and actual display costs separate. |
| [PROGRAM, ACL Findings 2026](https://aclanthology.org/2026.findings-acl.1090/) | A question has operations. Looking for one person's linked action and consequence differs from looking for two people's different experiences. Preserve the request's structure during retrieval. | Mistaking a conjunction about a single player for two independent needs creates evidence for an event nobody reported. |
| [OptiSet, EMNLP Findings 2026](https://aclanthology.org/2026.findings-emnlp.339/) | The best additional record depends on which evidence is already present. Compare case-level coverage of both required observations and inspect redundancy. | Complementarity gets lost when the first selection consumes all relevant slots. This experiment has no learned set ranker or synthesized preference labels. |
| [Scan or Index?, October 2026 preprint](https://arxiv.org/abs/2610.28957) | A scan can lose necessary evidence during reduction. Keep considered, shown and cited records separate and compare answers after reading. | A thorough search alone does not establish that a retrieved passage supports the answer. |

## Compiled material and conflicting accounts

| Source | Engineering question | Limitation |
| --- | --- | --- |
| [SemBench, Google Research](https://research.google/pubs/sembench-a-benchmark-for-semantic-query-processing-engines/) and [NL2Pipe, June 2026 preprint](https://arxiv.org/abs/2606.04641) | Can a designer express a precise condition, join or aggregation over reports without writing SQL? Can those operations be made inspectable and bounded? | Errors in mapping language to filters can silently bias a downstream comparison. |
| [Aggregation queries over unstructured text, February 2026 preprint](https://arxiv.org/abs/2602.01355) | Count only with a known universe and an explicit definition of inclusion. Distinguish finding a witness from finding all witnesses. | A top list, including a very good one, is unsuitable for estimating how common a player opinion is. Even the full release is a selected sample. |
| [Faithful Summarisation under Disagreement, January 2026 preprint](https://arxiv.org/abs/2601.04889) | Make conflicting views inspectable before generating text. Preserve a link to the individual report. | Opposite evaluations of two different aspects do not imply disagreement. The pages study uses labels as navigation cues and tests them against blind readings. It does not reproduce formal belief merging. |

## Interaction and evaluation

[MT-RAG-UN, ACL Findings 2026](https://aclanthology.org/2026.findings-acl.503/) provides a reason to test dependence on prior turns, ambiguous requests and unsupported inferences. A revision written into a self-contained prompt can test respect for a new constraint. It cannot measure conversational memory. Evaluate multi-turn state separately.

[Agentic Systems Need Multi-Run Evaluation, October 2026 preprint](https://arxiv.org/abs/2611.31266) studies instability across fresh calls. Exact receipt replay tests software reproducibility. Separate independent runs are necessary to estimate model instability. Selecting the best response from repeated runs would change the product.

[GameDevBench, ICML 2026](https://proceedings.mlr.press/v306/chi26a.html) and [GameCraft-Bench, June 2026 preprint](https://arxiv.org/abs/2606.17861) evaluate implementation and interaction. A blind preference between proposed edits is an intermediate outcome. Verify a maker's resulting behavior against executable rules before interpreting a design recommendation. Simulated agents can detect unreachable choices and rule violations. No amount of execution by itself establishes player enjoyment.
