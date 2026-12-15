# FunAtlas v0.2 · Design studio

A game maker brings a decision, revises the constraints, checks the evidence and can grant access to a completed game. The studio records what happened in the game separately from what a model or a player thinks happened.

## Architecture

| Layer | Implementation | What is verifiable |
| --- | --- | --- |
| Dataset | Versioned Steam catalog, source records, screening, reviewed notes and patch transitions | Source role, version when known, timestamp, digest and span |
| Consultation | Two DeepSeek Flash requests, optional source review, PostgreSQL full text and pgvector | Current question, retrieved keys, cited excerpts, model receipts and conditional calculations |
| Playtest | Opt-in isolated Chromium, Flash choosing legal buttons, fresh replay, one alternative click, design feedback | Runtime hashes, exact actions and observed states. A separate human vote can be discussed with explicit consent |

One edition contains 1,244 Steam listings. There are 717 screened descriptions covering 678 titles and 127 reviewed notes covering 32 focus games. Their union is 683 games. The remaining 561 have catalog metadata alone. The 127 reviewed notes comprise 49 historical changes and 78 player accounts. No new mass collection was needed. See [source construction](data.md) for the capture and review pipeline. This edition cannot support a cross-genre market claim.

The 19 historical exercises remain available for reproducing the pilot. Live dialogue never selects an exercise. The search query excludes study rows in SQL. Local ONNX inference embeds text only. DeepSeek Flash performs interpretation, writing, source review and game decisions. Provider model and fingerprint must match the recorded deployment. If that check fails the turn fails explicitly.

### Why these choices

| Research or precedent | Adaptation and limits |
| --- | --- |
| [Game Oracle MCP tools](https://www.game-oracle.com/help/mcp-server) | An agent can look up games and fetch evidence. FunAtlas additionally joins a design conversation to a separately authorized run of a specific local build. The comparison concerns documented interfaces only. |
| [CONQRR](https://aclanthology.org/2022.emnlp-main.679/) and [mtRAG](https://aclanthology.org/2025.tacl-1.36/) | Compare question rewriting with context concatenation and the last message alone. Include incomplete follow-ups and unanswerable cases. We did not train a query rewriter or use their benchmark data. |
| [ALCE](https://aclanthology.org/2023.emnlp-main.398/) and [RAGChecker](https://arxiv.org/abs/2408.08067) | Separate retrieval, excerpt integrity and semantic support. The checks below are local diagnostics. They are not ALCE or RAGChecker scores. |
| [Clarify When Necessary](https://aclanthology.org/2025.findings-naacl.306/) and [sycophancy research](https://arxiv.org/abs/2310.13548) | Look for a missing fact that would change a recommendation. Test corrections separately from pressure to endorse an invented number. |
| [MDA](https://www.cs.northwestern.edu/~hunicke/MDA.pdf) and [Player Experience Inventory](https://doi.org/10.1016/j.ijhcs.2019.102370) | A rule may change behavior, which may change experience. The proposal gives a competing explanation and a distinguishing test. No inventory score is inferred from gameplay. |
| [Social influence in Steam reviews](https://warwick.ac.uk/fac/soc/economics/research/centres/cage/manage/publications/wp714.2024.pdf) | An individual review is an attributed report. Votes and review sentiment do not automatically update the source library or establish a design effect. |
| [Towards LLM-Based Automatic Playtest](https://arxiv.org/abs/2507.09490) and [WebArena](https://arxiv.org/abs/2307.13854) | Separate the public observation, legal action, actual browser interaction and independent check. The present player uses visible text and a narrow web-game adapter. It cannot judge the art or feel of a gesture. |

[GraphRAG](https://microsoft.github.io/graphrag/) remains an option for cross-title synthesis. The corpus already has exact links between versions, games and notes. A model-generated mechanism graph could quietly turn a player explanation into an apparent cause. A future comparison should measure multi-hop retrieval and unsupported edges before committing to that cost. We did not benchmark graph indexing. The current implementation uses a small explicit pipeline with separately permissioned actions. It needs no hosted vector database, reasoning framework or background crawler.

## Retrieval experiment

The [41 existing queries](../../eval/v02/evidence.tsv) each target one known note. A second [12-item diagnostic](../../eval/v02/dialogue.tsv) supplies a previous statement separately from the follow-up. Targets were known during question writing. These are engineering checks, with no independent test-set claim. Query expansion uses the same Flash deployment and one stored set of [rewrites](../../eval/v02/design/rewrites) per item. The comparison reuses the identical target, questions, notes, index and ranking cutoff. Run counts reflect queries where the target appears at least once in the top five.

| Method | Single question, out of 41 | Follow-up, out of 12 |
| --- | ---: | ---: |
| Latest message, full text | 30 | 3 |
| Latest message, vector | 39 | 4 |
| Latest message, hybrid | 37 | 4 |
| Context plus original question, hybrid | 37 | 11 |
| Only Flash search phrases | 29 | 7 |
| Original question and expansion, pooled | 37 | 9 |
| Contextual question and expansion, pooled | 37 | 10 |
| Selected studio ranking | 37 | 11 |

The best stand-alone hit rate here belongs to vectors. The clearest improvement for follow-ups came from preserving the preceding statement. The studio keeps the first six contextual hybrid candidates, adds novel results from expansion and fills any empty places from the first search. This preserves the literal question and gives competing interpretations some room. It did not improve the top-five score over concatenation. The six-slot split is a design choice made after inspecting the comparison, and needs independent testing. The follow-up probe supplies a known previous statement. Live memory is a lossy model summary, so this test isolates a retrieval effect and does not measure end-to-end dialogue quality.

The [per-item lists and model latency](results/design/retrieval.json) include the losing configurations. Rescore the saved rewrites without a provider call from the repository root.

```sh
uv run --frozen python -m scripts.studio.design_retrieval \
  --cache eval/v02/design/rewrites --out /tmp/funatlas-retrieval.json
```

Using a new cache directory with `--live` incurs up to 53 initial rewrite requests plus possible schema repairs. Repeated model calls can produce different outputs. The frozen edition, cache and scoring code are the reproducibility boundary.

## Dialogue protocol

The first request identifies project constraints, corrections and search phrases. The current message, compact memory and at most two preceding question / answer excerpts form the context. The second request makes a proposal, answers a factual question, asks for clarification or signals insufficient evidence. A proposal identifies a rule, an observable action, a possible experience, another explanation and a test with a reversal condition. A source key must belong to this turn and its excerpt must occur literally in the indexed note. That text is a normalized note, not necessarily a verbatim Steam passage.

An optional experiment asks Flash to review answers against their sources. It sometimes removes supported facts, so this stage is disabled in the deployed system. Exact excerpts do not guarantee semantic support. Structured calculations use validated inputs and exact counts. The opening-hand calculator assumes disjoint copies, fixed payment and uniform sampling without replacement. It cannot resolve targets, card order or later spending.

Player notes are opt-in conversation input. A follow-up updates project memory only after a complete answer. Publication of a new edition remains an explicit review decision. A claim challenged in a single playtest does not become a universal rule.

## Opt-in game access

Run from a source checkout with a local PostgreSQL edition, Node 22, Playwright Chromium and Linux user namespaces. The game must expose the state in [the game contract](../../eval/v03/brief.txt) and visible buttons with `data-action` IDs. Its runtime consists of `index.html` and accepted assets. No remote URL, source tree outside that grant, existing session, credentials, solution paths or other builds are passed to the game. The trusted policy receives compact UI text, accessible names, public counters and recent moves. It sends these to Flash. This is a state-assisted browser test, not a pixel-only or arbitrary-game agent.

```sh
uv run --frozen python -m scripts.studio.game_review \
  --allow-game /path/to/approved-build --out /path/to/new-report --seed 733
```

Connect the maker via stdio after delivering the game. Call `playtest_report` for the build digest, then `start_playtest` with that digest. Read the same report until completion and use `offset` for later actions. The grant is copied once and supports one billed run, even on repeated calls. The process controls the path, seed and click limit. The maker cannot redirect the tool to an arbitrary target. The standalone equivalent is `python -m scripts.studio.game_player --allow-game ... --out ... --live`.

A first run on the original treatment lost at gate two. All 24 clicks replayed. Its first [draft](results/design/playtest/report.json) overgeneralized from a sparse excerpt, suggesting Ward had never been active. The [complete event log](results/design/playtest/clicks.jsonl) records Ward at steps 7 and 12. The [revised inspection](results/design/playtest/contrast.json) replays the exact decision at step 23 and clicks a different visible button. Fox Dash took progress from 27 to 34 with no energy remaining. Tailwind ended at 29 with one energy left. No later outcome for that branch is claimed. A completed loss is valid playtest evidence.

The post-build diagnostic is deliberately limited to one alternate legal click at the last decision. The scheduled player does not see this branch while playing. Reproducing a state validates the recorded input sequence, never a claim about enjoyment.
