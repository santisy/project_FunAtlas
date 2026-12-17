# Choosing the FunAtlas evidence engine

**16 December 2026 · v0.5 · Engineering decision**

An agent building a game needs to know what a player experienced, what changed in the game and which decisions its own prototype permits. A search match settles none of these questions by itself. The clearest failure in this study came from an account about a card appearing in the **next** shop. Both hosted answers used it for a question about the **second** shop. The record, title and quotation were all correct. The timing was unsupported.

We kept the versioned PostgreSQL store and the existing keyword-constrained vector search. We improved the text-only path for player accounts, added inspection of individual search ranks and made it possible to request just a search plan and the records. Hosted replacements failed one or more safety or quality checks. **Collection remains paused.** There is no demonstrated improvement in human enjoyment.

[Run the study](../../research/maker_workflows/engine/README.md) · [Machine-readable results](../../research/maker_workflows/engine/results.json) · [Connect to the snapshot](snapshot.md#connect-a-maker-over-mcp)

See the [17 December follow-up](engine-decision.md) for the 804-request comparison and the optional investigation server.

## What to use

| Maker's task | Selected path | Boundary |
| --- | --- | --- |
| Find a player report | `find_examples` with `channel=players`, then `inspect_evidence` | Start with the original wording and an explicit genre when appropriate. Search results are candidates. |
| Look for different wording | Try `match=semantic` on a vector installation | Keep a close analogy separate from direct support. |
| Explain a rank or read another page | `research_player_experience` | Each list and the exact merge are inspectable. Page cursors bind the edition, query and review state. |
| Ask for a plan without a writer | `prepare_evidence` in a configured v0.5 session | Flash plans a query. The client receives up to eight local records, their limits and an inspection request. No generated recommendation. |
| Discuss a change or challenge advice | `consult_design` | Hosted. The maker controls the rules. Check proposed arithmetic, legal choices and actual cited text. |
| Review an idea inside the maker's own agent | `read_player_evidence` or `review_design_decision` | Optional MCP prompts. The server renders the prompt without contacting a model. Use of the design prompt has no demonstrated incremental benefit here. |
| Compare themes across reports | Optional `browse_mechanisms` | Available only with an explicitly selected, validated set of pages. No automatic updates or approval. |

### Why the old result was insufficient

The [v0.4 protocol](../v04/engine.md#registered-retrieval-comparison) measured whether a designated record appeared in the first five candidates. The author saw the record. Scoped search found 63 of 72, up from 52. With a game name it found 57/60. Without one it found 6/12. This evidence supported keeping a scoped index. It could not validate open-ended maker questions, downstream explanations, the choice of rank weights or the value of another million reviews. The old mistake was carrying this narrow result into those decisions.

The dataset stays at **7,300 catalog entries, 5,155 titles with records and 20,114 searchable records**. There are 16,365 Steam review notes, 205 discussion notes, 2,346 announcements, 481 Wikipedia notes and 717 catalog leads. We used the bundled English paraphrases. We neither collected more material nor rejudged private raw passages. Data conversion can remove a crucial detail before retrieval ever sees it.

### Why keep PostgreSQL and pgvector

The required unit is a statement bound to a source, title, version, condition and limit. PostgreSQL lets the same read transaction pin an edition, filter by title, source, genre and project exclusions, and return its supporting record. At this size the [vector search](../../src/funatlas/studio/retrieval.py) can calculate exact cosine distances over eligible records. There is no approximation setting to blame for missing an item. This decision is scoped to the current corpus. We did not benchmark alternative database products or million-record vector indexes.

The existing multilingual E5 encoder is used only for search. All hosted planning and writing used a single DeepSeek Flash deployment. The local transport uses MCP over stdio. We did not use a local generative model to judge or answer questions.

We checked the database independently. The [NumPy scan](../../research/maker_workflows/engine/vector_check.py) reconstructed each eligible set from the public pack, rounded the same E5 embeddings to the stored precision, normalized them in double precision and scored every eligible item. Across 78 earlier and 60 new requests it made 381,110 comparisons. **All 1,104 positions in the 138 semantic top eights matched the actual MCP results**. None of the 16,570 player passages overflowed the encoder's 256-token window. This checks distance calculation for these inputs. It cannot certify that E5 represents the intended relation, that the chosen scope is appropriate or that the English paraphrase kept every important detail.

| Path | What produces the order |
| --- | --- |
| Text-only `find_examples` | For anonymous player searches on the regular v0.5 edition, alternate statement-only [SQLite FTS5 BM25](https://www.sqlite.org/fts5.html#the_bm25_function) with the PostgreSQL text results, starting with the statement. Deduplicate and honor filters. Explicit title and cross-genre paths keep their existing behavior. |
| Vector `find_examples` | Merge text and exact vector lists with reciprocal ranks, retaining text matches for the default anchored mode. Semantic mode uses the vector list alone. |
| Rank inspection | PostgreSQL text, statement-only BM25 and optional E5 each supply at most 40 keys. Sum `1 / (60 + rank)` over available lists, starting at rank one. A missing key contributes zero. Ties use the record key. See [the implementation](../../src/funatlas/studio/player_research.py). |
| Hosted consultation | [The earlier weighting](../../src/funatlas/studio/design_evidence.py) gives text `1 / (5 + i)` and vectors `1.5 / (5 + i)` with zero-based position `i`. Add half the best rewrite contribution. Apply pins and diversity, then a writer budget. A second search can change the final input. These weights are heuristics. |
| Planning only | Use the existing planner and scoped search, force the source route before retrieving, take eight records, and stop. Keep the inferred task visible for diagnosis. No writer, source claim or new conversation turn. |

### How first place became twenty-second

The [rank reconstruction](../../research/maker_workflows/engine/orders.py) checked 6,912 positions across four ways of combining lists for 36 known-record questions and 113 search phrases. The following example comes from the third trial, T05. It illustrates why a rank always needs the name of its list.

A maker asked how a player felt after an hour and what the food menu had to do with it. The record for *VR The Diner Duo* mentioned repetition and limited burger choices. It led the original cosine list. Two additional searches looked for early impressions and menu usability. It missed both of their top 40s.

| Record | Original vector position | First rewrite | Second rewrite | Sum of reciprocal ranks | Combined position |
| --- | ---: | ---: | ---: | ---: | ---: |
| Leading record | 19 | 9 | 1 | 0.04354442 | 1 |
| Other record with the same total as the target | — | 1 | — | 0.01639344 | 21 |
| Diner account | 1 | — | — | 0.01639344 | 22 |

The first sum is `1/79 + 1/69 + 1/61`. Twenty records outscored the diner account. Another tied it at `1/61` and sorted earlier by key. These positions describe one diagnostic merge. Under the older hosted weighting the account ranked second, then fourth after diversity. It was fourth in the original writer input and first in the new writer input. **Both readers still flagged both answers** for denying the link to menu variety. The source reached the model. A change to the database would leave this particular interpretation error unexplained.

## Where did the evidence go?

We pooled the visible records for 42 unconstrained questions across three hosted studies. The pool included text search, anchored vectors, semantic-only search, one or two pages of three-list fusion and both hosted writer inputs. Two independent, masked AI readings covered 1,154 distinct question, game and statement combinations. They agreed on 1,092. The readers jointly identified 24 direct statements for **12 questions** and at least a useful observation for **29**.

| Fate of a direct answer, 42 common questions | Anchored client | Three-list client | Incumbent hosted |
| --- | ---: | ---: | ---: |
| No jointly direct record in the observed pool | 30 | 30 | 30 |
| Direct somewhere in the pool, absent from this input | 7 | 7 | 5 |
| Present in this input, left unselected | 2 | 1 | 3 |
| Selected, answer fell short | 0 | 0 | 0 |
| Answer jointly direct | 3 | 4 | 4 |

The answer assessments and the record assessments are separate readings. No direct answer contradicted the pooled record assessment. The first row is **unresolved**, not a count of missing facts in the entire database. The audit cannot see discarded capture details, unindexed reviews or records outside all the tested lists. Expanding the archive based on this row would repeat the original error. The [opportunity study](../../research/maker_workflows/engine/exposure-plan.md) keeps that limitation explicit.

On the same 42 questions, a directly supporting record appeared in 4 text-only windows, 5 anchored windows, 5 three-list windows, 7 double pages, 9 semantic-only windows and 7 incumbent writer inputs. The three experimental writer inputs together had 11. These are opportunities. The hosted trials varied in size and process. Their shortlists did not reliably become good answers.

The 36 questions written against a known record give a different picture. The intended key appeared in the first eight for 25 text, 24 anchored, 25 semantic and 28 three-list queries. A second page raised the last count to 29. In the 24-target subset with a shared planner, PostgreSQL text found 19 in the first ten, exact cosine 17, statement BM25 19 and the incumbent weighting 21. In the next 12, the wider method offered all 12 to its shortlister and retained all 12 in the writer input. It cited 10. Several stages can fail independently.

### Why the hosted input lacked direct evidence on five questions

We [reconstructed every search](../../research/maker_workflows/engine/free-orders.md) for these 42 questions. That included 24 retries, of which 23 were discarded. The 169 search phrases produced 66 sets of text and vector lists. We independently replayed all 660 selections against the recorded writer inputs. The 12 questions with known direct support had 24 qualifying keys. Eleven had a qualifying key in the retained search pool, seven still had one in the first ten after weighting and the same seven retained one after diversity. Four answers used one successfully. None of the discarded searches supplied a previously identified direct key that was absent from the final input. Other records seen only during discarded searches did not receive a new grade.

| Question | Best weighted place among direct accounts | Earliest place if selection continued beyond ten | What the additional search did |
| --- | ---: | ---: | --- |
| N02 · Skip a card reward | 12 | 14 | No retry. The two records changed order. The one at 12 would have come 20th. |
| N05 · Hints in stages | 18 | 32 | A second search put the account tenth by weight. Repetition penalties kept it out. |
| E03 · Accidental puzzle solution | 17 | 43 | The retry missed it in all lists. |
| E07 · Lost offline earnings | Outside all lists | — | Both searches missed the known record in each top 40. |
| W07 · Very little time to play | 27 | 25 | No retry. |

**N05 shows the cost of an assumption.** A reader asked how someone felt about receiving hints one step at a time. On the retry, a matching account ranked seventh by cosine and missed the lexical list. That gave it a starting weight of 1.5 / 11, or 0.13636. The first nine choices included seven other reactions and two positive stances. The selection rule treated another reaction as repetition even though the question asked for a reaction. It divided by 1.70 and 1.30, leaving 0.06170. A different record with a starting weight of 0.10 scored 0.07692 after its adjustment and took slot ten. Continuing the same rule would put the direct account fifteenth. Both the original and the retry therefore missed it, for different reasons. This example shows a specific failure of the diversity heuristic. Turning it off on the retained searches would leave the same seven questions with known support.

Continuing the recorded order to 12, 16, 24 and 32 on each final search would expose a known direct record on 7, 8, 8 and 10 questions respectively. Only the first ten actually went to these writers. These counts cover only the previously graded subset. The remaining records have incomplete judgments, and none of the larger windows was used to generate an answer. The interactive report shows each phrase and, for candidates that were passed over, the comparison for slot ten. Open **Clients → N05 → What took the tenth slot?** to inspect the example.

## What changed for agents?

**Text-only search.** Two authors without access to the data wrote 48 questions. Two masked readers graded 537 distinct records in both lists and agreed on 494. Both had to endorse the same record. No query rewriting, encoder or hosted call was used.

| Measure on 48 questions | Earlier | New | Gains / losses | Exact paired p |
| --- | ---: | ---: | ---: | ---: |
| Direct record in first 8, primary | 2 | 3 | 1 / 0 | 1.000 |
| Useful record at 1 | 16 | 25 | 13 / 4 | .0490 |
| Useful record in first 3 | 22 | 36 | 14 / 0 | .00012 |
| Useful record in first 8 | 32 | 41 | 9 / 0 | .00391 |

The change improves **discovery of related evidence**. The primary endpoint remains inconclusive. The earlier 25 targeted review questions stayed at 22/25 at eight, improving from 13 to 16 at one. The 36 mixed-source controls stayed at 32/36 at eight. The unchanged vector path found 24/25 and 34/36 at eight. The [text-only scope](../../src/funatlas/studio/channel_search.py) is deliberately narrow.

**Agent answers.** Within each client comparison we used the same question, limits, rendered fields, instruction, family of isolated Codex clients and a 60-word answer budget. Each result was read back through `inspect_evidence`. Neither client saw ranks, target IDs, criteria or the other method. The harness relayed real MCP records to clean contexts. It did not measure whether a maker autonomously decides to call a tool.

| Conditions, separate studies | Direct | Useful including direct | Unsupported flags |
| --- | ---: | ---: | ---: |
| Anchored, 66 previously seen prompts | 9 | 45 | 1 |
| Three-list fusion, same 66 | 12 | 46 | 2 |
| Incumbent hosted, same 66, different stack | 14 | 28 | 18 |
| Anchored, 60 fresh prompts | 17 | 46 | 1 |
| Semantic only, same fresh 60 | 15 | 46 | 1 |

Fusion gained three direct answers and lost none (paired p = .25). It gained five useful responses and lost four. On 42 free questions both had 28 useful answers. The additional unsupported answer failed the [client rule](../../research/maker_workflows/engine/agent-plan.md). The hosted comparator changed model, budget, rewriting and prompt. Its difference cannot be credited solely to a retriever.

Semantic search looked promising in the retrospective pool. On [36 new free questions](../../research/maker_workflows/engine/semantic-plan.md) it gave 2 direct answers against 5 for anchored, losing three and gaining none (p = .25). Useful answers rose from 22 to 24 with one unsupported answer in each. In 12 new known-target questions both found and directly answered 11. On 12 minimally altered questions, direct answers were 1 and 2 respectively. A different account may support an altered question. No changed question was presumed unanswerable. Neither candidate earned a default switch. The samples are too small to establish universal superiority.

For scale, the approximate 95% Wilson intervals for the two free-question direct rates are 6.1–28.7% for anchored and 1.5–18.1% for semantic. These are marginal intervals under a binomial model. The paired result above uses the three questions where the judgments differed. Shared authors and genre quotas further limit extrapolation to real game makers.

## The hosted decision

The original hosted route is the comparator, not a gold standard. An answer is **direct** only if both readers find one complete account supporting all material conditions and the answer. **Useful** includes direct and a relevant observation that explicitly acknowledges the gap. **Flagged** means either reader saw a material unsupported claim, including a misleading caveat. Rows with neither support nor a flag include honest misses. Each study has its own question set and assessment.

| Panel | Method | Direct | Useful | Flagged |
| --- | --- | ---: | ---: | ---: |
| 30 public development questions | Original writer | 2 | 16 | 4 |
| Same | Single read over a wider window | 2 | 19 | 8 |
| Same | Rerank and read | 4 | 19 | 3 |
| Same | Wider read with wiki pages | 1 | 14 | 11 |
| 20 earlier independent questions, now public | Incumbent → staged reader | 1 → 1 | 9 → 12 | 7 → 2 |
| [First confirmation](../../research/maker_workflows/engine/blind-plan.md), 24 new free questions | Incumbent → staged reader | 1 → 2 | 3 → 9 | 5 → 4 |
| [Second confirmation](../../research/maker_workflows/engine/second-plan.md), 60 new questions | Incumbent → stricter verifier | 26 → 16 | 46 → 41 | 9 → 12 |
| [Third confirmation](../../research/maker_workflows/engine/bridge-plan.md), 30 new questions | Incumbent → short passage writer | 10 → 12 | 15 → 16 | 9 → 12 |

* The first candidate gained six useful responses, lost none (p = .03125) and passed its initial screen. Only one additional response was direct. The two planners ran independently. A single small comparison does not resolve the choice.
* The next two studies shared the first planner receipt across each pair and alternated execution order. They tested **different** reader designs on fresh cases. In round two, the direct comparison gained 2 and lost 12 (p = .01294). On 24 targets, 23 direct answers fell to 13. In the 24 altered cases the number flagged fell from 4 to 1. The verifier sometimes denied explicit evidence, including annoyance in both the level menu and the levels themselves (T06). In 12 free questions useful answers rose from 6 to 9. Protecting one subset at the expense of the rest failed the decision rule.
* Two development checks reused the second study. A compact verifier gave 26 direct, 40 useful and 10 flagged. Another answering check gave 30, 40 and 6. The latter recovered 24 of 24 targets and produced six flags on edited questions against zero for its paired incumbent. We rejected it before testing the new passage writer.
* The passage writer had access to the intended note for all 12 new targets. On the full 30, it gained two direct answers with zero losses (p = .50). Useful answers on the six free questions fell from three to one. Flags increased in each stratum. X02, the second-shop question, shows the difference between source authenticity and logical support.

The [verification code](../../research/maker_workflows/engine/reconstruct.py) established that all 60 incumbent answers and prompts in the second study were identical across three assessments. Their direct counts stayed at 26, useful counts were 46, 53 and 46, and flags were **9, 1 and 2**. Small differences in flags should be interpreted cautiously. We keep the prespecified safety rule within each panel and publish individual reasons. No pooled judge or relabeling was used to reverse a decision.

### What the server now guarantees

[The citation boundary](../../src/funatlas/studio/source_boundary.py) checks the visible keys, order, source identity, edition, exact text and scope of an ordinary v0.5 source answer. Uncited prose is replaced with a bounded message and excluded from suggestion memory. This applies to clarifying and insufficient answers too. With a citation, the client gets an inspection request and must still check the interpretation.

We reapplied this boundary to 364 historical turns. It left 102 other-intent outputs unchanged. Of 262 source outputs, 231 were attached to inspectable records, 25 had no citation and six had an empty candidate list. Three flagged outputs and zero jointly useful outputs were withheld. **All three were from the rejected third candidate.** Readers had flagged 56 of the 231 attached outputs. The boundary prevents one failure class. It does not certify a cited interpretation.

Six of the 268 historical first-turn research outputs had been routed to design. `prepare_evidence` lets the maker explicitly request records regardless of that inference. We replayed the first planner through the actual MCP tool on all 268 instances, counting a shared plan in each logical route. All 2,144 records matched inspection. On the 134 incumbent requests, planner-only replay used 134 calls against 379, and peak-rate model units equivalent to CNY 0.16349832 against CNY 0.93250672. This excludes the client model that must read the results. It recovered 27 of the 36 intended records at eight. This is a cost and scope check on prior requests, with no measurement of final answer quality on that new route.

### How we used LLM Wiki

We found no record of the earlier release implementing the [LLM Wiki pattern](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f). Its Wikipedia ingester is a different feature. This study implemented an optional layer of persistent mechanism pages built from reviewed records. We kept the underlying notes, versioned links, topic index and validation separate. [WiCER](https://arxiv.org/abs/2605.07068) identifies information loss during compilation as a problem. [Retrieval as Reasoning](https://arxiv.org/abs/2605.25480) motivates testing what an agent can find and inspect during a session.

The [compiler](../../research/maker_workflows/engine/pages.md) considered up to 24 records per topic without seeing the test questions. It produced 27 populated pages from 34 topics. Five failed validation and two were empty. All 168 entries, representing 157 distinct records and 149 games, were re-inspected. No matched contrasting pair survived on these pages. Compilation cost 42 Flash calls, CNY 0.13489544 at the peak rate.

Nine previously confirmed statements supported seven of 30 public questions. These labels are a lower bound. Making room for page links introduced 185 different question–record pairs across 29 questions. In the same bounded windows, known hits at 10, 24 and 48 went from **4, 6, 7** without pages to **2, 5, 7** with them. They broadened exploration but displaced useful evidence early. We keep them out of the default input. A page cannot silently authorize a claim, self-edit the source corpus or turn a maker's criticism into a player fact.

## What about design advice?

A complete proposal must obey the rules and arithmetic, change one feasible setting, give distinct predictions about the **same reachable voluntary choice** and measure that event over comparable eligible opportunities with a reversal condition. A revision must use the new information. A useful clarification can still fall short of a complete proposal. The outcomes measure written advice about synthetic games.

| Set | Rule-compliant, incumbent → candidate | Complete, incumbent → candidate |
| --- | ---: | ---: |
| First round, 12 initial decisions | 4 → 4 | 0 → 1 |
| Same games, 12 revisions | 3 → 2 | 1 → 0 |
| Second round, 12 initial decisions | 8 → 8 | 3 → 2 |
| Same games, 12 revisions | 3 → 8 | 0 → 3 |
| Same 12 second-round problems with the incumbent's prior advice fixed | 3 → 5 | 0 → 0 |

In a 24-task development comparison, the original proposal writer completed 8, omitting the evidence completed 7, and a literal-rule version completed 9. An early structured writer failed validation on 19 of 24 and completed none. Structural failure stays in the denominator. The first hosted replacement lost a revision. The second improved revisions but lost a first turn. In the [fixed-history trial](../../research/maker_workflows/engine/correction-plan.md), use of the observation improved from 4 to 9 but valid competing predictions fell from 3 to 0. Both six-task halves finished with zero complete answers under either condition. One candidate was structurally invalid.

We also relayed a [user-selected MCP prompt](https://modelcontextprotocol.io/specification/2025-11-25/server/prompts) to isolated Codex clients. Six contexts produced 72 answers to 36 paired tasks. Both conditions used the same rules, question, prior suggestion, observation and 180-word ceiling. Two blind readers accepted every answer. Each condition had **12/12 initial, 12/12 fresh revisions and 12/12 earlier revisions**. The common baseline already requested predictions and a reversal. The test hit a ceiling and shows no incremental benefit. Neither arm created a playable build. No human preference is inferred.

## Reliability, cost and reproducibility

We ran two local load trials, each with 792 searches and 792 inspections of 6,336 records, comparing whole search digests and inspected statements. There were no failed or changed replies. One stdio process served each run. These are local observations on a four-vCPU host with cached weights. The quieter run started in 8.46 seconds and the mixed-workload run in 9.47 seconds. The table includes both search and inspection, measured from the start of a request within the concurrency limit. It excludes SSH, browser rendering and hosted generation.

| Concurrent requests | Anchored p95, ms | Three-list p95, ms | Anchored under load, ms | Three-list under load, ms |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 297 | 350 | 352 | 420 |
| 4 | 419 | 430 | 519 | 584 |
| 8 | 785 | 777 | 935 | 947 |

| Hosted study | Unique calls | Summed model ms per turn, median / p95, incumbent | Candidate | Metered CNY at peak rate |
| --- | ---: | ---: | ---: | ---: |
| Earlier 20 | 131 | 3,197 / 4,596 | 2,582 / 3,591 | 0.283635 |
| First | 303 | 3,456 / 7,435 | 3,317 / 7,738 | 0.857722 |
| Second | 515 | 2,819 / 8,000 | 4,295 / 16,426 | 1.602096 |
| Third | 143 | 2,003 / 4,090 | 2,317 / 3,599 | 0.364520 |

All 364 MCP turns returned a structured result. Format fallbacks occurred on one first-round and nine second-round candidate turns. Timings sum provider-observed model call durations per logical turn. Shared plans count in both logical latencies and only once in charges. Development and compilation trials are included in the following total.

The offline audit matched **1,709 receipts** to the study rows in the private meter. There were 1,695 stops and 14 length truncations. Prompt tokens totaled 1,870,166 including 540,148 cache hits, plus 285,361 generated tokens. [The accounting procedure](../../src/funatlas/studio/billing.py) estimates **CNY 4.96452992** against a self-imposed CNY 5 study limit. This is a conservative tariff calculation, not an invoice. It covers this Flash study alone, excluding prior collection, client subscriptions and server costs. The archive contains study receipts without the private ledger.

**Software scope.** The non-live studio suite passed 2,413 tests against an isolated PostgreSQL 17 instance. The same tests passed in a second environment installed from the lockfile, using a clean source tree and the engine changes. Coverage in both runs was 6,814 of 7,549 studio statements (90.26%), excluding child processes. These runs verify the exported scope. An earlier run against the entire working directory had 84 setup errors in local, untracked legacy tests and one failure against a later draft of the response-review report. The published report covers 80 cases. The separate draft covers 171 and depends on an unadmitted wave. Both were verified against their own inputs. We left the draft and publication state unchanged. See [the verification guide](../../research/maker_workflows/engine/README.md) for the exact boundaries.

### Interpretation and next decision

The [agentic retrieval comparison](https://aclanthology.org/2026.acl-long.1705/) and [paired component substitutions](https://aclanthology.org/2026.docinsights-1.22/) motivate testing the delivered answer after a change. [Sufficient Context](https://research.google/pubs/sufficient-context-a-new-lens-on-retrieval-augmented-generation-systems/) motivates grading support in the input separately. [MTRAG-UN](https://aclanthology.org/2026.findings-acl.503/) and [RECOR](https://aclanthology.org/2026.findings-acl.129/) motivate multi-turn and missing-evidence tests. We tested local variants of listwise selection and independent verification, inspired by [RankLLM](https://github.com/castorini/rank_llm) and [Chain-of-Verification](https://aclanthology.org/2024.findings-acl.212/). We did not run those projects' benchmarks or establish state-of-the-art performance.

Across 18 masked panels, 530 question occurrences yielded 1,291 within-panel distinct responses, each graded twice. Several panels reuse tasks, so these are not 530 independent samples. AI authors and readers share a model family. Paired sign tests use only discordant pairs, are two-sided and have no multiple-testing correction. Related target and edit cases are correlated. Interpret these values descriptively. The earlier reserved study signatures were checked without opening its private questions.

Before approving more processing, audit specific unresolved questions against **already held** sources with a documented provenance check. Distinguish absent information from lost extraction detail, filtering, retrieval and selection. Test a proposed change on unseen maker requests with blinded answer assessment, separate eligibility and outcome checks, and a cost per additional supported answer. Recheck high-impact disagreements with independent human readers. An improvement in records or ranks alone does not justify a larger run.
