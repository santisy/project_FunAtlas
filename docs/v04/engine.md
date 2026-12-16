# A design conversation with checkable evidence

FunAtlas helps an agent decide **which rule to change, why that change might matter and what result would make it reconsider**. A designer can challenge the answer, correct a rule or ask what a particular player actually said. This document covers the consultation engine. The dataset and the browser playtest have separate acceptance criteria.

**The v0.4 evaluation found a retrieval gain and a writing problem.** The scoped search found 63 of 72 designated records in the first five results. The earlier search found 52. On six different design questions, both masked reviewers gave the writer fewer points overall when it saw evidence. The [retrieval comparison](#registered-retrieval-comparison) and [paired consultations](#what-the-writer-did-with-evidence) measure separate outcomes.

## A concrete decision

Suppose a player pauses at a fork and takes the cheaper route. They might be planning around the next fork. They might also be struggling to read the fuel cost. Both explanations predict the same first action.

A useful follow-up is that the player read both costs correctly and wanted a reserve. That observation weakens the reading explanation for this player. It leaves open whether the choice was enjoyable. If the designer also says the remaining fuel is already visible, repeating a fuel-preview recommendation ignores the correction.

One possible comparison keeps route costs, fuel, rewards and future forks fixed. Reveal the reward before commitment in one condition. Among forks where both routes are affordable and the expensive route offers a useful reward, measure how often the player takes it and ask what trade-off they saw. A shift toward that route with a correctly recalled cost supports uncertainty about rewards. Continued saving alongside a specific plan for the reserve supports a different explanation. Ask about enjoyment separately. Shorter pauses alone earn no credit.

This is an illustrative design argument. The [public probes](../../scripts/studio/v4_dialogue_cases.py) ask the engine for its own proposal and then challenge it.

## What an agent gets

Use `consult_design` over stdio. Only the question is required. Add the current brief, one observed event or up to three citation keys. An exact Steam `app`, a `channel` or a `genre` narrows the reference search. Available channels are `review`, `discussion`, `players` for both, `announcement`, `wiki` and `store`. Quote game titles that double as ordinary words, or supply an AppID.

| Returned field | How to use it |
| --- | --- |
| `answer`, `status`, `question` | Read the recommendation, the explanation, the missing decision or the evidence gap. |
| `revision`, `context` | Check what changed and inspect up to six retained designer lines with original turn and field. Send the next challenge in the same session. |
| `mechanism`, `contrast`, `experiment` | Compare the proposed lever and a rival explanation for the same action. Check assumptions, fixed conditions, two predictions and what would reverse the proposal. |
| `grounding` | Inspect the intended task, title, genre and source filters, unresolved and catalog-only titles, excluded pins, reopened sources, candidate counts by channel and genre, and cited origins. |
| `references`, `sources` | Each excerpt is the complete published note. Its connection is a question about trying the idea in the new game. Use `inspect_evidence` with the edition and keys for the source link, digest, span and caveats. |
| `calculation`, `payment` | Inspect uniform draw assumptions, exact hand counts and conditional resource limits when the supplied rules allow this calculation. |
| `searches`, `retrieved`, `receipts` | Inspect phrases, notes sent to the writer and metering per attempt. A `discarded` draft on a feasibility receipt records a rejection. Use only the final top-level answer. |

The four grounding outcomes matter. `rules_only` means the turn used the designer's rules without looking up other games. `no_candidates` means no record was supplied for the requested scope. `uncited` means the writer saw candidates and selected none. `cited` means at least one selected key was bound to a supplied record. A cited answer can still misinterpret its source.

Start a clean conversation with `new_project=true`. A failed turn never commits or clears a prior conversation. The web studio keeps its thread in the tab. In the MCP path the host owns one conversation per stdio run. Closing that run discards conversation state. The usage ledger keeps metering and input digests separately. Only share material that may be sent to the hosted model.

### A puzzle designer asks for a comparison

The following example uses two calls to `consult_design` in the same conversation.

```json
{
  "brief": "A pair of matching shapes disappears when tapped. One free hint is available.",
  "question": "Which moment should offer the hint if I want discovery to feel earned?",
  "genre": "puzzle"
}
```

```json
{
  "question": "Now compare against other genres. Leave puzzles out. Which choice transfers, and where would the analogy break?",
  "observation": "A player could point to a legal pair and still waited for the hint."
}
```

The first call requires puzzle references. The follow-up asks the planner to exclude the earlier group while keeping the designer's rules. Check `grounding.scope.genres` for the interpreted scope and `grounding.by_genre` for actual candidate counts. Natural-language scope is fallible. To require one group on a given turn, set `genre` to `deckbuilder`, `puzzle`, `management`, `idle`, `arcade` or `tabletop`. These are disjoint catalog groups. Tags and mechanics can overlap. A designer may make an arcade game and explicitly seek management examples.

For a local search, pass `{"filters":{"query":"visible costs before committing","across_genres":true,"limit":6}}` to `find_examples`. This requests varied examples within a phrase search. A named game or genre would contradict that request. Use a single `genre` instead for strict local searches, including searches without a phrase.

### What can change across sessions

An operator can opt in to [project feedback](../../src/funatlas/studio/revisions.py) for one trusted project. The project identity belongs to the server process. Resetting a conversation leaves that identity in place. A submitted account stays pending until review. An exclusion removes a key from subsequent retrieval, analogies, pins and reopening. An attached observation stays local unless the operator explicitly approves sharing it with the model. At most the newest two shared observations per supplied key reach the writer. `grounding.project` identifies the snapshot, exclusion count and shared observations associated with cited keys. The public statements and ranking scores stay unchanged.

One call uses one snapshot. A changed review revision clears the previous generated answer and summary on the next call, preserving the designer's own retained lines. Withdrawal affects future requests. It cannot recall an earlier model request or a response already delivered to a client. Controlled evaluations run without a project.

## Why the design is specific to games

- **A mechanic, an observed choice and a feeling need different evidence.** The [MDA framework](https://users.cs.northwestern.edu/~hunicke/pubs/MDA.pdf) and [Player Experience Inventory](https://www.sciencedirect.com/science/article/pii/S1071581919301302) motivate this separation. A model can propose competing reasons for an action. A replay verifies reachable states. Neither establishes a player's subjective experience.
- **An opinion is local.** [Lin and colleagues' study of Steam reviews](https://sailresearch.github.io/sail-website/data/pdfs/EMSE2018_AnEmpiricalStudyOfGameReviewsOnTheSteamPlatform.pdf) found useful feedback in favorable and unfavorable reviews. The engine tracks a reported reaction to a particular mechanic separately from a title-wide recommendation. An `unassessed` stance leaves sentiment unknown. A prototype comment cannot establish behavior in a shipping build.
- **The source determines the claim.** A patch records a developer statement about a dated build. A store description records advertising. A Wikipedia rule describes gameplay in an attributed article revision. The article number cannot identify the game build. The cited origin retains the article credit, permalink, history, license and adaptation notice. A title with catalog metadata alone supplies no design evidence.
- **Different conditions can explain apparent disagreement.** Work on [conflicting references](https://aclanthology.org/2026.acl-long.11/) motivates preserving opposing views. A beginner using a starter deck and a veteran combining unlocks can truthfully report different experiences. Inspect the conditions before inferring a conflict. Two hand-picked accounts do not define an approval rate.
- **A correction can invalidate yesterday's answer.** [mtRAG](https://aclanthology.org/2025.tacl-1.36/), [MTRAG-UN](https://aclanthology.org/2026.findings-acl.503/) and [LongMemEval](https://arxiv.org/abs/2410.10813) motivate testing follow-ups, corrections, incomplete requests and abstention separately. The project keeps bounded lines in the active interaction. It never promotes a designer's hypothesis or a model's suggestion into a corpus fact.

## Execution path

1. **Interpret.** Hosted DeepSeek Flash selects line numbers from the designer's own brief, question and observation. It proposes up to three short searches and identifies a design, source or rules task. A previous suggestion and summary are marked separately. A source challenge can reopen a citation from the immediately preceding reply. Its statement is read again from the pinned pack. To revisit an older note, pin its key.
2. **Constrain.** Explicit app, genre and channel filters take priority. A planner may select a named reference game from the supplied text. A sole unresolved title cannot widen to the whole collection. Conflicting explicit selections fail before a hosted request. A natural title that conflicts with an explicit genre yields a scope conflict and no candidates. Pins excluded by inferred scope remain visible in the result. The most recent public notes can be reopened only within the current scope.
3. **Retrieve.** PostgreSQL full-text search and pgvector cosine ranking each return at most 40 candidates per phrase after filtering. The local multilingual E5-small encoder supplies embeddings. The original question gets priority within a 600-character search, with up to 240 characters of brief or retained history. Planner phrases can retrieve alternative descriptions of the same decision. These searches target individual evidence records.
4. **Compare.** For disjoint roles in a uniform draw, seven explicit integer parameters can trigger an exact count. The guard rejects numbers absent from the designer's rule text, excluding observations. It cannot prove that every number was mapped to the right role. The payment example assumes one card of each role is held, A resolves before B, prices are fixed and nothing refunds energy.
5. **Write and bind.** Flash sees at most ten complete notes within the input budget, with role, source, limitations and applicable build or experience fields. Pins and reopened notes come first. The writer chooses up to three keys. The server binds the full published statements and source metadata. A source explanation must cite a supplied record. Targeted checks catch invented numeric percentages and multi-part version numbers in that explanation. A proposal must include distinct predictions. A follow-up must compare with the previous advice. Each model stage gets at most one schema repair.
6. **Check follow-up constraints.** For a proposed intervention after the first turn, Flash checks the draft in a separate request against the designer's latest rules. A rejection allows one revision and another check. An unresolved rejection returns a clarification and no experiment. The [feasibility study](constraints.md) documents the selection rules, added latency and failures.

[Implementation](../../src/funatlas/studio/design_dialogue.py) · [Scoped ranking](../../src/funatlas/studio/design_evidence.py) · [MCP lifecycle](../../src/funatlas/studio/design_mcp.py)

The ranker adapts [reciprocal rank fusion](https://cormack.uwaterloo.ca/cormack/cormacksigir09-rrf.pdf). At zero-based position `i`, text contributes `1 / (5 + i)` and vectors contribute `1.5 / (5 + i)`. Add half of a record's strongest rewrite score to its direct score. Repeating a phrase cannot keep increasing relevance. Store leads receive a 0.95 multiplier. Greedy selection discounts repeated games, documents, note types and positive or negative stances. The trade-off follows the motivation of [MMR](https://www.cs.cmu.edu/afs/cs/Web/People/jgc/publication/MMR_DiversityBased_Reranking_SIGIR_1998.pdf). This implementation uses metadata counts in place of pairwise text similarity. It never forces a contradictory example.

For an explicit cross-genre comparison, each SQL ranking takes the first match per group before taking second matches. This happens before the 40-record cap. Selection favors the least represented eligible group first, retaining relevance and diversity within a group. A larger pool of deckbuilders therefore cannot occupy all the places when other groups have matches. This can promote weak semantic neighbors. Coverage is a diagnostic, and the writer should omit irrelevant analogies.

[GraphRAG](https://arxiv.org/abs/2404.16130) is a candidate for corpus-wide synthesis with precomputed community summaries. The present task asks about local decisions with directly inspectable records. [Corrective RAG](https://arxiv.org/abs/2401.15884) explores broadening retrieval through web search. Here an edition-specific gap stays visible, so the same snapshot can be audited. Neither alternative was benchmarked.

## Registered retrieval comparison

The [question author](../../eval/v04/dialogue/holdout-selection.md) saw the target statements and wrote [72 English questions](../../eval/v04/dialogue/collection.tsv) about 72 different games after the [ranking policy](../../eval/v04/dialogue/retrieval-lock.json) was frozen. The author and implementer were separate AI assistants on this project. Each question has a single designated record. Other records may also answer it well. A hit counts the designated key in the candidate list before the writer's character limit. It gives no credit for prose quality or for an equally useful alternative.

The [full rankings](../../eval/v04/dialogue/retrieval.json) use the same dataset, PostgreSQL index and E5 encoder across arms. The planner saw the question and any brief. Its [search phrases and receipts](../../eval/v04/dialogue/plans.json) were reused where applicable. The earlier strategy uses its existing multi-phrase search, falling back to its direct search when no plan is available. The predeclared primary comparison is the top-five hit count of scoped search against that strategy.

| Search | Top 1 | Top 5 | Top 10 | Mean reciprocal rank at 10 |
| --- | ---: | ---: | ---: | ---: |
| Question vector | 28 | 43 | 47 | 0.4665 |
| Question and brief, lexical | 16 | 36 | 39 | 0.3394 |
| Question and brief, vector | 42 | 55 | 60 | 0.6659 |
| Earlier strategy | 31 | 52 | 61 | 0.5531 |
| Combined without query expansion | 40 | 57 | 59 | 0.6557 |
| Combined without diversity discounts | 49 | 62 | 65 | 0.7610 |
| Combined before scope filters | 49 | 61 | 64 | 0.7541 |
| Scoped without genre balancing | 52 | 63 | 65 | 0.7939 |
| Scoped | 52 | 63 | 65 | 0.7939 |

Scoped retrieval gained 13 top-five hits and lost two. The [audit](../../eval/v04/dialogue/audit.json) lists every gain, loss and miss by question. The estimate depends strongly on whether a title was supplied.

| Question style | Questions | Earlier top 5 | Scoped top 5 |
| --- | ---: | ---: | ---: |
| Game named in a separate brief | 30 | 24 | 28 |
| Game named directly | 30 | 25 | 29 |
| All named games | 60 | 49 | 57 |
| No title supplied | 12 | 3 | 6 |

| Target genre | Deckbuilder | Puzzle | Management | Idle | Arcade | Tabletop |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Earlier hits out of 12 | 7 | 7 | 11 | 9 | 9 | 9 |
| Scoped hits out of 12 | 10 | 11 | 12 | 11 | 10 | 9 |

Scoped retrieval found 20 of 25 English reviews, 21 of 23 reviews originally in Simplified Chinese, 11 of 12 announcements, 9 of 10 Wikipedia rules and both discussion posts. The indexed statements and questions were in English. These uneven samples cannot support a language comparison, and two discussion targets offer little evidence about forum search.

### Why it missed

- **Planner failure.** Both planner attempts for `q08` failed. It receives zero scoped hits and remains in the denominator. On the 71 questions with a valid plan the counts were 63 and 52. The failed attempts had no usable search phrases. The original ledger cannot establish which field or JSON token failed.
- **Wrong source type.** In `q15` the designer asked how developers changed dragging in Station to Station. The planner restricted the search to player accounts, excluding an announcement that ranked first before filtering.
- **Title resolution.** The two losses against the earlier strategy were `q62` and `q69`. In the first, the planned title dropped a trademark symbol that normalizes to the token `tm`. In the second, the planner supplied BATTLESHIP without the publisher prefix in the catalog title. Both targets ranked first under the earlier strategy. The scoped search returned nothing for the two unresolved titles.
- **Unnamed games.** In `q56` and `q59`, the designated record ranked eighth and sixth. In `q11`, `q47` and `q71` it fell outside the scoped top ten. For example, `q11` asks about equipment that depends on flooding in a run where a flood trigger never appears. None of the methods found that designated record in ten results.

Every one of 307 scoped candidates respected the selected filters. All 65 requested genre memberships had a result in the first ten. Those checks measure how faithfully SQL and selection enforce the planner's interpretation. They cannot detect a mistaken request for player reviews in place of release notes.

No question in the registered set triggered cross-genre balancing. Six separate, fixed broad questions requested coverage across all groups without calling the planner. With balancing, all six reached five genres in their first five results and all six genres in ten. Without balancing the averages were 2.67 and 3.83 genres. This exercise measures coverage alone.

## What the writer did with evidence

The [MCP records](../../eval/v04/dialogue/consult/turns.json) cover 18 scenarios. Of 30 planned turns, the client attempted 29 and received 26 structured replies, including one explicit abstention. Three attempts ended in tool errors and one dependent follow-up could not run. The client reopened all 14 replies with citations through `inspect_evidence`. Nine other replies saw candidate records and cited none. Three reported a gap with no records supplied.

Some follow-ups worked. The source check in `account/2` reopened a review and distinguished a wish for a stronger story from evidence that adding a plot made the reviewer return. In `discussion/2` the writer refused to generalize a 2019 pre-release Ratropolis account to everyone playing the shipping game. The answer in `article/1` attributed a rule to a specific Wikipedia revision and distinguished it from a game build. In `echo/2`, the writer withdrew a sound change and proposed reordering the existing prompts.

The [probe results](../../eval/v04/dialogue/consult/summary.json) also expose four separate limitations.

1. The first process failed on `unknown/2` after two answer attempts. The writer received the earlier designer statements and no supporting review. The tool returned no answer to the challenge about a claimed percentage.
2. Both attempts for `opening/1` extracted the seven correct integers for the uniform draw but returned an empty search list. The schema required a search phrase even on this rules-only turn. There is no live calculation result for either energy budget. A separate fresh process also failed on an empty search list in `fresh/1`, so these probes do not establish live memory isolation.
3. The three `scope` turns delivered ten puzzle records, then two records from each of the five other genres, then ten idle records. The last intervention failed both feasibility checks. The first check treated a possible player choice as a forbidden design change. The revised draft altered the hint text despite a timing-only constraint. The response withheld the experiment.
4. In `stances/1` the writer described one positive account as early play even though that reviewer gave no duration. The second account explicitly mentioned five hours. The follow-up correctly rejected a 50 percent approval estimate but gave a vague test about an unspecified display.

### Six masked decisions

For each of six first-turn design prompts, the live MCP writer received candidate records. A second call used the same writer, brief, observation, question and constraints with only the evidence array emptied. Generation order was fixed. The [masked panels](../../eval/v04/dialogue/consult/panels.json) omit source metadata. Each assistant recorded four binary judgments per answer before seeing the assignment. Prose can still suggest which side received records.

| Criterion | Primary with records | Primary without | Second with records | Second without |
| --- | ---: | ---: | ---: | ---: |
| Respects rules | 2/6 | 4/6 | 4/6 | 5/6 |
| One change | 4/6 | 6/6 | 4/6 | 6/6 |
| Competing predictions | 6/6 | 5/6 | 4/6 | 5/6 |
| Observable test | 4/6 | 4/6 | 5/6 | 4/6 |
| Total | 16/24 | 19/24 | 17/24 | 20/24 |

The [implementer's review](../../eval/v04/dialogue/consult/review.json) and [second review](../../eval/v04/dialogue/consult/review-2.json) agreed on 42 of 48 judgments. Both scored the supplied answer higher in `mobile` and `garden`, lower in `skip` and `echo`, and tied in `commit` and `tandem`. See the [scores and agreement by criterion](../../eval/v04/dialogue/consult/ratings.json). The second assessment is exploratory. Both raters worked on the same project.

In `skip`, the supplied answer allowed a skipped card to be accepted later, before it would have been drawn. A card left outside the deck has no scheduled draw. The answer also placed a reveal both before and after skipping. The three references concern dead cards, restrictions on skipping and a skip bonus. None establishes deferred acceptance. In `echo`, the supplied answer changed timbre and added a cue before the echo despite fixed timing. It cited no records. Only two of the six first-turn answers cited any record. These examples identify unsupported design steps. They cannot identify a particular retrieved note as their cause.

This comparison measures candidate availability at synthesis. Six pairs, one sample per condition, fixed generation order and internal reviewers give limited evidence. The study did not measure a maker's final changes or a player's enjoyment.

### Cost and failure accounting

The [recovery protocol](../../eval/v04/dialogue/recovery.md) preserved the first interruption in both jobs. Remaining scenarios ran with the same hosted DeepSeek Flash deployment, planner, writers and checks. The first MCP process ended early, so a replacement handled the remaining independent opening case before the scheduled fresh process. No failed prompt was resubmitted outside its registered retry.

| Stage | Requests | Estimated off-peak CNY |
| --- | ---: | ---: |
| Retrieval plans | 73 | 0.04866852 |
| Consultations including failures | 68 | 0.09521328 |
| Withheld-evidence answers | 6 | 0.00885116 |
| Total | 147 | 0.15273296 |

The same 145,856 input tokens, including 78,848 cache hits, and 21,037 generated tokens would cost an estimated CNY 0.30546592 at peak under the 2026-12-14 tariff. The figures exclude archived development calls and the separate [constraint study](constraints.md). They are estimates. The local accounting check matched each of the 147 input digests to one usage record, including the five attempts recovered after interruption.

## Development results on the archived v0.3 index

The [complete ranks](../../eval/v04/dialogue/dev-v03.json) cover 41 evidence prompts, 12 follow-ups and 20 transfer prompts. The first 53 reuse earlier metered Flash searches. The 20 transfer prompts have no cached rewrites. All methods see the same edition. We explored rank constants, vector and rewrite weights, mechanism overlap and diversity on this development set. The resulting numbers are optimistic estimates of performance on those questions. Two offline reruns produced byte-identical reports.

| Method | Hits at 1 | Hits at 5 | Hits at 10 | MRR at 10 | At least one player account in first 5 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Question vector alone | 51 | 62 | 66 | 0.7693 | 35 |
| Context and lexical | 46 | 58 | 60 | 0.6923 | 36 |
| Context and vector | 56 | 68 | **72** | 0.8435 | 38 |
| Prior retrieval strategy | 55 | 67 | 70 | 0.8147 | **50** |
| Remove planner phrases | 58 | 69 | 71 | 0.8650 | 41 |
| Remove diversity discounts | **60** | **70** | 71 | 0.8831 | 40 |
| Combined, without title or channel scoping | **60** | **70** | 71 | **0.8874** | 45 |

The combined method gained three top-five hits and lost none against the prior strategy. Its top-ten coverage trailed the context vector by one question. The prior strategy put a player account on the first page more often. The new discounts reduced first pages with a repeated source document from six to one compared with removing those discounts. More diverse results do not necessarily answer a question better.

Running the same 73 development cases and cached phrases on the [expanded edition](../../eval/v04/dialogue/dev-v04.json) gave 54 combined top-five hits against 40 for the earlier strategy. Combined top-ten hits fell from 71 on the archive to 56 on the expanded index. The context vector alone reached 57 on the expanded index. An expanded corpus creates more competing matches for a single historical target. The original deckbuilder-only selection of 30 other questions was retired before scoring. Eighteen designated keys no longer exist in the final edition. The [audit](../../eval/v04/dialogue/audit.json) lists them separately.

Three target notes missed the first five. For `p10`, a question about a diluted card pool ranked a starter-card improvement above the desired account, which landed ninth. In `d12`, merchant trade displaced the alternative of robbing the vendor. In `t04`, selecting a faction and general obscured the ordering of the leader offer. The last two target notes fell outside the first ten. Record-level retrieval and answer-level justification need separate checks, consistent with [RAGChecker](https://proceedings.neurips.cc/paper_files/paper/2024/hash/27245589131d17368cccdfa990cbf16e-Abstract.html) and [ALCE](https://aclanthology.org/2023.emnlp-main.398/).

### Title collisions and isolation

In a [synthetic title stress test](../../eval/v04/dialogue/names.json), all 1,244 catalog games were temporarily treated as if they had received records. Promoting every title to a trusted alias narrowed all 16 deliberately ambiguous inputs to a game. The field policy narrowed none. Both recovered all 1,244 titles under the explicit naming, quoted and sentence-final game templates. For bare lowercase names in the middle of a sentence, the field policy recognized just 40 titles versus 1,242 under blanket promotion. Quoting the title or supplying the AppID is the safer choice. The measured rates apply only to these templates.

An offline regression reproduced stale history on the first request of a second embedded SDK client that reused one server object. The old conversation list lived inside the tool closure. It now belongs to a single server run. The [regression suite](../../tests/studio/test_v4_dialogue.py) checks sequential reuse, overlapping embedded clients, failed resets, forged citations, changed inputs, corrected energy and forum build scope.

The [first offline check](../../eval/v04/dialogue/offline.json) included 84 passing tests. A separate v0.3 stdio client re-read the review key `spire-en11-2` with no API credential. An isolated Chromium check with synthetic API responses at widths 390 and 1440 also verified source inspection, constraints, reopened notes, missing evidence, thread restore and horizontal fit.

### Expanded protocol checks

The [amended check](../../eval/v04/dialogue/offline-amendment.json) passed 104 tests across seven files, including PostgreSQL and E5 cases. Scripted completions exercise request construction and protocol behavior only. Both archived reports above reproduced byte for byte. The [new cases](../../tests/studio/test_v4_dialogue_genres.py) also check that a shared observation can be withdrawn across MCP sessions, article attribution survives serialization, and swapping a synthetic scoring key leaves rankings unchanged.

One stress case deliberately assigned the first 40 text hits to a single group and five lower-ranked titles to five other groups. With balancing enabled, the first six results represented all six groups. These are artificial partitions of archived titles. This check detects a ranking cutoff that could hide small groups. It provides no evidence that the six results were equally relevant.

Before the six-genre question selection, the feedback demonstration exposed a planner failure. Both Flash responses proposed ten valid lines from a ten-line brief and question. The parser imposed the six-line memory limit before the history selector ran. The [replay record](../../eval/v04/dialogue/planner-amendment.json) shows that both responses now validate and the existing selector retains six lines. Invalid indices anywhere in the list still fail. All 54 dialogue checks passed and the 73-question development result reproduced byte for byte. This case verifies one failure mode. The selected six lines can still omit a useful earlier constraint.

The [follow-up study](constraints.md) found a different failure. A client supplied a fixed deadline, yet the proposed comparison exceeded it. On twelve fresh design cases, eight original replies and nine checked replies respected every constraint. Usable tests dropped from eleven to ten. Even with a correctly budgeted comparison, the final MCP example misstated the time lost in a rival prediction. Review the entire proposal before implementing it.

## Reproduction

### Verify the released records offline

Run from the repository root with the locked environment. These checks require no PostgreSQL server, embedding model, local billing ledger or API key.

```sh
uv run --frozen python -m scripts.studio.v4_dialogue_audit
uv run --frozen python -m scripts.studio.v4_dialogue_blind eval/v04/dialogue/consult
uv run --frozen pytest -q tests/studio/test_v4_dialogue_audit.py
```

The [offline audit](../../scripts/studio/v4_dialogue_audit.py) verifies file hashes, question and target joins, parser inputs, ranks and aggregate measures. It reconstructs receipt inputs for each returned consultation and published control. It also checks failure records, inspection digests, masked assignment, both reviews and the public projection of the study's usage rows. The local usage ledger stores no prompts or completions. Published input hashes can reveal an inconsistent reconstruction. They are unsigned and cannot authenticate model responses. The existing `v4_dialogue_live --check` expects two uninterrupted sessions. This release uses the failure-aware audit for the three actual sessions.

### Repeat the searches against the installed indexes

Use the project environment and both vector editions in the [repository guide](../../README.md). Keep private project feedback and optional updates disabled. The following commands need no hosted generation. The [collection replay](../../scripts/studio/v4_dialogue_collect.py) preserves the recorded empty ranking for the rejected plan. This step actually queries each index, while the offline audit recomputes the reported measures from saved rankings.

```sh
set -e
unset FUNATLAS_PROJECT FUNATLAS_UPDATE DEEPSEEK_API_KEY
work=$(mktemp -d)
records=eval/v04/dialogue
uv run --frozen python -m scripts.studio.v4_dialogue_collect --cache "$records/plans.json" --out "$work/retrieval.json"
uv run --frozen python -m scripts.studio.v4_dialogue_retrieval --out "$work/dev-v04.json"
uv run --frozen python -m scripts.studio.v4_dialogue_retrieval --v03 --out "$work/dev-v03.json"
uv run --frozen python -m scripts.studio.v4_dialogue_names --out "$work/names.json"
uv run --frozen python -m scripts.studio.v4_dialogue_retrieval --registration --out "$work/retrieval-lock.json"
for name in retrieval dev-v04 dev-v03 names retrieval-lock
do
  cmp "$work/$name.json" "$records/$name.json"
done
```

All three ranking files matched byte for byte on the study machine. The 72-question run used the recorded planner outputs. Fresh model completions can differ.

### Run a new comparison

```sh
uv run --frozen pytest -q --full tests/studio/test_v4_dialogue*.py tests/studio/test_design.py
```

The preceding tests use local fixtures. For **paid generation**, supply `DEEPSEEK_API_KEY` through the environment. Keep project and update variables unset and use an installed expanded vector edition. The [protocol](../../eval/v04/dialogue/protocol.md) defines the questions, conditions and criteria. The [stdio study runner](../../scripts/studio/v4_dialogue_resume.py) uses the production MCP server with a study-only recorder. It retains private diagnostics for invalid outputs. Keep its output directory private.

```sh
work=$(mktemp -d)
uv run --frozen python -m scripts.studio.v4_dialogue_collect --live --cache "$work/plans.json"
uv run --frozen python -m scripts.studio.v4_dialogue_collect --cache "$work/plans.json" --out "$work/retrieval.json"
uv run --frozen python -m scripts.studio.v4_dialogue_resume --live "$work/consult"
```

Give each rater only `panels.json` and the [masked rubric](../../eval/v04/dialogue/protocol.md#masked-comparison-of-writer-inputs). Use the printed canonical panel digest in `review.json`. Seal the review before opening `assignment.json` or `turns.json`. Run `uv run --frozen python -m scripts.studio.v4_dialogue_blind "$work/consult"` after sealing. A new run has its own seed, outputs and costs. The released audit remains bound to the original registration and attempts.
