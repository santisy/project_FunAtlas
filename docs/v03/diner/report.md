# FunAtlas v0.3 · Midnight Noodle Club

**Technical report · 15 December 2026 UTC · Spoilers below**

Two isolated makers produced playable games. The connected maker asked three design questions, looked up precedents, inspected four sources and received an independent playtest before its second turn. The control completed the same two assignments without a research service. The principal result is a reproducible chain from a question through a challenged interpretation to a change on screen. One comparison cannot tell us which game a population would prefer or how much the service contributed.

## What a designer can learn from the comparison

At one point in the draft, two cards each made zero immediate matches. One set up a winning sequence. The other looked identical in the preview. Both were labeled “Ladle only.” A designer looking only at the last move would have seen a clear win and loss warning and might have left the earlier ambiguity untouched.

The maker rejected an extra warning at the finish. Instead it added a “Prep for Yuki” label to one of the earlier cards and named the follow-up ingredient. A touch test reproduced the same board, the changed label and the same winning continuation in both builds. This is a change in the information available at a decision. No human comprehension score follows from that observation.

The other maker also made a substantive revision. It split misleading per-customer totals and changed the opening effect of a Lucky card. A positive outcome on either side can come from the maker's own investigation. Both independently chose a ladle that carries an ingredient between plays. Their shared motif is evidence against attributing that invention to FunAtlas.

## Study design

Two independent implementations of a new ramen deckbuilder form the study pair. Both received the same English assignment, the same three original PNGs in the same order, the same follow-up request and the same offline preview tool. They made their own layouts and rules. Identical assets control image inputs. They leave composition, animation, choice wording and gameplay free to vary.

| Condition | Direct customer choice | Ordered cooking |
| --- | --- | --- |
| Research access | None | Required use of FunAtlas |
| Maker | Codex CLI 0.177.4, gpt-6.3-astra, high | Same |
| Prior threads and turns | 0 and 0 | 0 and 0 |
| Preview calls | 10 then 6 | 10 then 6 |
| Development commands | 55 | 33 |
| Nonzero command statuses | 3 | 2 |
| FunAtlas tools completed | 0 | 6 of 6 |
| Answered design questions | 0 | 3 |
| Draft and revision wall time in seconds | 1,003.10 and 478.29 | 924.24 and 306.58 |
| Cumulative output tokens | 44,546 | 40,583 |
| Final HTML digest prefix | `7670b7f134df` | `3810ac7e74e8` |

The two-turn limit, 1,800-second time limit per turn, cumulative 64,000 output tokens and 230 command ceiling were identical. The connected condition also consumed separate service compute and waited for a draft trial. This estimates the experience of giving a maker a research service plus feedback under required use. It cannot isolate optional adoption, retrieval alone, extra inference, or the effect of any one rule.

Each workspace began with only the artwork. Linux namespaces separated the game directories, scratch space, profile and services. The CLI used a read-only login and provider transport. The maker shell had no network or access to the login. Thread fingerprints differ. The two user-message digests match across arms at both turns. The CLI's built-in discovery operations are distinct from FunAtlas calls. Five development commands returned nonzero statuses across the pair. Their hashes and exit codes are retained. The published record excludes private command bodies and internal deliberation. The final tests were rerun independently on the delivered bytes.

The browser randomizes A/B assignment separately from maker order. Both games start at seed 733. A player can switch tabs without losing state and can decline to choose a winner. Visiting both versions unlocks the ballot. It does not establish comparable exposure or prove that someone finished a run. The source and evidence ship with the viewer, so the reveal is a presentation blind only. No real votes, personal notes or human preference estimates are in this report.

## The six calls and the two different move-19 states

| Call | What actually happened |
| --- | --- |
| 1 · `consult_design` | The maker asked how to make a scarce ingredient worth saving. The first answer proposed two flavor tokens. |
| 2 · `consult_design` | Six available plays and six required ingredients challenged that cost. The maker suggested remembering the last card. The response dropped the threshold and proposed guaranteed opening access plus a limited redraw. |
| 3 · `find_examples` | A separate semantic search returned eight ranked analogies. They were candidates for inspection. |
| 4 · `inspect_evidence` | The maker opened records for Dicey Dungeons, Balatro, Into The Grid and StarVaders. The maker credited guaranteed opening access and a limited refresh to this research. A specific equipment guarantee and an Intel-priced reward reroll do not prescribe the rules of a cooking game. |
| 5 · `playtest_report` | The maker received its own immutable draft digest, 22 verified clicks, a different final action and the critique. |
| 6 · `consult_design` | The maker challenged the proposed final cue. The existing mobile preview already differentiated the two final outcomes. The recommendation moved to earlier preparation. |

**Draft trial.** The player won in 22 clicks. At step 22 the observed choice served both bowls. Trying another card from exactly that state lost. In a separate UI probe after the first 18 draft actions, `cook2 → cook1 → cook5` finished both builds. The final label disambiguates `cook2` from `cook0`. The response on call 6 went too far in declaring the old cue unambiguous. A bot's success cannot establish whether humans understand it.

**Final trial.** A fresh policy trajectory diverged earlier and lost on click 24. The alternative last click also lost. The draft and final move-19 states have different histories. The two outcomes cannot be read as a before-and-after estimate of difficulty.

**Additional search after the study.** Enumerating legal continuations backwards along the final trace checked 2,216 alternative nodes. The original action at step 19 took the route beyond recovery. From the same pre-action state, `undo → cook3 → cook2 → cook1 → cook5` led to a win in 23 total moves. A fresh Chromium context clicked the entire route through visible controls and verified the endpoint. A three-node budget returned `budget_limit`. It made no claim of impossibility. The maker never saw this later analysis. The dashboard shows it as a separate replay.

**Control revision.** Choose Lucky after the first shift and give Lucky Scallion to Dot from the empty ladle. In the draft the card filled one request and prepared a wild scoop. In the revision it fills Scallion and Broth for the same cost and still prepares a wild scoop. A different issue involved displaying the total of both customers as one customer's gain. The tests check the two gains separately.

## Data and retrieval

The snapshot joins 1,244 released Steam titles, 717 store leads, 145 dated changes and 88 individual accounts. There are 687 titles with a citable item and 40 focus titles. The latest 106 reviewed spans came from 17 games. The bundle has 1,731 source versions. A clean rebuild from the retained private capture reproduced all added records byte for byte. Digests verify span identity. They cannot establish interpretation or the truth of a player's explanation. See `docs/v03/diner/data.md` for the candidate and exclusion counts.

PostgreSQL handles typed relationships, full-text queries, pgvector search and pinned editions. A local fixed encoder ranks text. Hosted DeepSeek Flash updates a short project memory, proposes queries and drafts advice from retrieved records. The live engine does not route questions through the 19 historical exercises. Optional deterministic tools answer narrowly specified probability and rule questions.

The user question and recent context remain a primary search path. The model can offer other phrases. The system favors reviewed notes and discounts repeating a single game. Explicit patch requests have a separate search pass to keep different requested mechanics visible. An English mechanism vocabulary affects ranking but never modifies source text. The design draws on the evaluation questions in [mtRAG](https://aclanthology.org/2025.tacl-1.36/), [ALCE](https://aclanthology.org/2023.emnlp-main.398/) and [RAGChecker](https://arxiv.org/abs/2408.08067). Our small benchmarks and probes are project-specific.

| Task | Lexical | Vector | Combined or contextual method |
| --- | ---: | ---: | ---: |
| 41 fixed evidence questions, target in first five | 31 | 38 | 38 with Studio |
| 12 follow-ups, target in first five | 4 | 5 | 11 with direct context, 11 with Studio |
| 20 authored development questions, target in first five | 17 | 19 | 18 with fusion, 18 with mechanism weighting |

A hit means one designated source appeared. It does not establish that every supplied source was relevant or the resulting answer sound. Direct context substantially helped on this follow-up set. A generated rewrite alone hit 8 of 12. The new weighting has no demonstrated general advantage over vector search. The development set was written against the pack and is unsuitable as a blind benchmark.

The earlier seven lookup requests were replayed with their original arguments. Three filter-only requests previously failed validation. Two of those now have direct matches. The third returned related items only. Across all seven there are two exact-result pages, one similarity page and four explicitly labeled alternatives-only pages. The system preserves missing evidence. It does not manufacture an exact refund rule by dropping the requested phase.

A real consultation asked for dated guarantees and rerolls together. The original context missed the Into The Grid reroll. The maker recovered it in a separate lookup. A later retrieval change put that record third with the original generated expansions held fixed. A fresh two-stage Flash response then cited it. The original evidence remains intact. The revised retrieval experiment is stored separately in `recheck.json`.

## Can the answer change without inventing evidence?

Replaying the original pair of opening questions through a fresh stdio server produced two distinct answers. The first discussed whether guaranteeing an early choice would make the opening predictable. The second used the provided ten-card, five-draw, three-energy state. The calculator returned 146 payable hands out of 252 under uniform sampling. Sequence, earlier spending, targets and resolution can still prevent the combo. This conditional baseline counts affordable hands. Whether a player completes the combo is a separate question.

In a separate live WebKit test, the designer pinned an actual reroll record and supplied one fictional observation. After an initial 17-second pause and a stress comment, the follow-up added correct card recognition, a longer pause, enjoyment of planning and a coin needed at the next shop. The first system correctly recognized uncertainty but then inferred that rerolls could only help alongside a skip option. That inference was unsupported despite a real, correctly quoted patch.

The revision keeps the complete source statement and limitation separate from a proposed transfer question. The validator checks keys, excerpt membership and question form. The same two inputs in a new browser tab produced a different first answer and a follow-up centered on shop affordability and regret. The original unsupported requirement was absent. The revised first answer still called confusion more likely without sufficient evidence. The format reduces one kind of misuse and cannot guarantee entailment. Each test used fresh model responses. The examples reveal failure modes, and do not isolate the effect of a prompt change. The two transcripts and pins are in `studio-dialogue.json` and `studio-checked.json`.

A playtest observation remains distinct from a player preference and a dated source. A proposed correction should link all three to the exact rule, build and decision. Promotion requires a new evaluated data revision. No unsupervised retraining or vote-to-fact conversion runs here.

## What failed in later consultations

The same two questions, patch pin and single observation were reused in six WebKit sessions. Each session began with an empty tab. The following record is ordered by attempt. Each row points to a complete two-turn conversation under `docs/v03/diner/`.

| Record | Observation and decision |
| --- | --- |
| `studio-dialogue.json` | A valid excerpt led to an unsupported claim that a skip was necessary. |
| `studio-checked.json` | Turning transfer claims into questions preserved the source boundary better. The answer still ranked explanations without adequate support. |
| `studio-priority.json` | The writer distinguished a cheap test from a likely cause. One question still implied that a priced reroll was free. Explicit comparisons of this kind now trigger validation. |
| `studio-scope.json` | The proposal measured skips that the designer had never said were possible. The source game had that action. |
| `studio-game-only.json` | Restricting the experiment to the designer's stated controls moved the follow-up to reported regret and the player's explanation of their pick. |
| `studio-final.json` | The final version offered competing accounts, then suggested asking about deck fit after the new observation. The four cited statements matched their records. The writer still assumed a common reward pool and overstated what a longer pause establishes. |

**An additional model check produced false positives.** A separate Flash pass saw the designer's inputs and each of the first eight proposals without outside sources. It objected six times. In one instance it correctly challenged a likelihood claim. It also objected that a proposed free-reroll test needed to be available already. These are qualitative examples without independent adjudication. The service keeps this check offline as a diagnostic. See `rule-review.json` for the exact concerns, matching spans, prompt hashes and receipts.

**A valid answer could disappear because a quote was copied from the wrong field.** A later opening-hand test failed validation after its retry. A diagnostic replay showed the writer had copied the interpretation limit for `grid-patch05-c` into the excerpt field twice. The first failure did not preserve the rejected text, so only the replay identifies the specific mismatch. The new writer chooses record keys. The service checks membership and uniqueness, binds the complete statement directly and supplies the limit separately. The model cannot overwrite the source text. It may still choose a weak analogy.

**A valid count still needed an energy trace.** The next attempt got the count right and gave an unclear example of earlier spending. The final service computes the first amount of unrelated spending that would block a pair. With both cards held, fixed costs and no refunds, three energy pays one then two, leaving zero. Spending one elsewhere first leaves only one after setup. This conditional example assumes two distinct cards. See `citation-failure.json`, `opening-record.json` and `opening-final.json`. The maker study predates these changes. Its original replies remain intact.

## Verification of the delivered games

| Independent check | Direct customer choice | Ordered cooking |
| --- | ---: | ---: |
| Sampled seeds with a verified winning path | 128 of 128 | 128 of 128 |
| Actions replayed on those paths | 2,582 | 2,533 |
| Opening actions with a win at seed 733 | 11 of 11 | 5 of 5 |
| Random transitions tested | 1,141 | 1,213 |
| Invalid action probes | 1,269 | 1,341 |
| UI states checked over nine viewport sizes | 351 | 360 |
| Seed 733 win and loss with mouse, keyboard and touch | 6 of 6 | 6 of 6 |

A search over each game's actual rules found winning paths without reading the maker's solution file. An independent Chromium run replayed them through the public game adapter. Separate input tests pressed actual buttons and compared every transition with the expected state. All 256 random walks lost. That is a useful warning about possible difficulty. Reachability alone says little about whether players will discover the solution. No claim covers all seeds or all possible sequences.

**Voting and record review.** Both Chromium and Linux WebKit switched games without losing progress, selected a preference, reopened the ballot and compared the exported data with a temporary SQLite inbox. Discarding the first acknowledgement forced resubmission with the same ID. The two sends produced one row. A second ballot on a phone-sized viewport produced a second row. Each browser used a separate disposable inbox. The 22-, 24- and 23-click replays ran from start to end in both the hosted and the offline views. The offline page made no network requests.

**What the checks caught.** A button moved under a touch press on narrow screens. The display fix is applied to both frames. A WebKit request omitted the expected origin, so a vote failed. The client now uses a same-origin referrer policy on these requests. The server continues to reject other origins. A variable in the Studio handoff was out of scope. The updated browser check follows the discussion link, verifies the comparison context and restores two archived conversations, including the energy calculation and the evidence display.

**Scope.** The Studio test suite passed 165 checks. Coverage was 92% of Python statements in `funatlas.studio`. Browser and game tests run separately. The live loopback service was checked without writing real votes. Tests used Chromium 160.0.8195.19 and WebKit 27.2 on Linux. A physical Mac, Safari, the user's SSH route and real player comprehension were outside this run. The exact build identifiers and test summaries are in `verification.json` and `browser/`.

## Reproduction and decisions still open

**Two attempts did not reach the ballot.** Three consultation calls were denied before inference in the first attempt. The clean maker profile then permitted the scoped consultation tool. A second run exited with status 143 before delivery. Its cause remains undetermined. That run also exposed a search page limit of eight. The new range is one to sixteen. The complete pair was the first to satisfy the revised checks. The technical failures and the accepted run appear in `attempts.json`. This selection prevents a zero-use treatment from qualifying and makes these results conditional on completing the protocol.

**Compute.** The accepted comparison used 56 hosted Flash completions. Three two-stage design answers, two two-stage critiques and 46 browser actions consumed 44,267 input tokens, including 3,456 cached tokens, and 3,816 output tokens. The configured upper tariff gives an estimated CNY 0.11228824 for this subset. This estimate excludes the maker sessions, failed studies, data preparation and later diagnostics. The model ID is `deepseek-flash`. The deployment fingerprint in the receipts is `73542ed2c8053d571c85d712aa4ac397`. The ledger is a local estimate. Provider charges may differ.

**Repeat the study checks.** Start with `README.md` in the source archive. The commands in `docs/v03/diner/reproduce.md` check the prompts, reference art, assumptions, released games and records without repeating paid generation. A separate guide at `docs/v03/diner/data.md` describes source access, exclusions and the limits of reconstruction. A new live model call or a refreshed Steam capture may yield different data. No raw player inbox, service credential or browser profile is distributed.

**Next research decision.** Separate adoption, design consultation and playtest feedback in future comparisons. One useful design would randomize those capabilities across several matched maker pairs and reserve fresh tasks before inspecting the results. Compare with a control that receives equal review time. Randomize play order independently and measure both preference and a specific comprehension task. For the preparation hint, ask players what will happen on the next two moves before they commit. Record wrong predictions, uncertainty and enjoyment separately. A player may correctly predict a move and still dislike the mechanic.

**Interpretation.** This release demonstrates a working interaction, a challenged recommendation, an observable revision and a counterfactual route through an actual loss. It leaves the human benefit open. A reproducible game state lets the designer challenge advice against the rules. It cannot determine what made a game enjoyable.
