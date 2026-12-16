# Dialogue evaluation protocol

The development questions may inform implementation choices. The independent retrieval set stays sealed until the retrieval policy is fixed. The dialogue scenarios are separate, public stress tests. A successful answer needs more than a working tool call.

## Retrieval

### Scope amendment on 2026-12-15 at 15:00 UTC

The [first registration](retrieval-lock-1.json) covered deckbuilders. Before evaluating any held-out question the project added five disjoint catalog groups for puzzles, management, idle, arcade and tabletop games. The original retrieval policy lacked hard genre boundaries and could let the largest group dominate broad comparisons. The original question set is retired from this comparison. The retrieval implementer has seen neither its questions nor any replacement cases. This amendment precedes implementation and the preparation of a new independent collection-wide set.

The [amended registration](retrieval-lock.json) binds the expanded policy before the new questions are shared. Preserve the original primary endpoint. Report per-genre hit counts, coverage of requested genres, scope violations and the impact of genre balancing separately. Use the same evidence edition, public question and history across comparable arms. A catalog listing alone cannot count as a retrieved source. A changed data edition can change results even if code hashes match.

An independent question author selects one identifiable note per question, then writes a natural paraphrase. Cover all six groups with a mix of reviews, public forum comments, dated changes, Wikipedia rules where available and decisions requiring a short prior description. Avoid copying a whole statement or naming the answer key. Tab-separated columns are `id`, `key`, `history` and `question`. Both IDs and target keys must be unique. A matching SHA-256 is required before reading the set for evaluation.

Each arm receives the same question and history unless the arm explicitly removes history. The planner receives only the public inputs. Its searches, scopes and metering receipts can be cached by request digest. Retrieval operates on the same frozen SQL and embedding edition across arms. The target key is used for scoring only. The primary comparison counts questions where the designated note occurs among the first five candidates under scoped retrieval versus the legacy strategy. Publish ranks, paired gains and losses, including misses. These are candidate lists before the writer's character budget. Other records may support equally good answers. Keep the held-out numbers separate from development results.

### Scope and representation

The group for scoring is the designated title's primary genre. For the scoped method, count every candidate outside the planner's selected games, groups or channels as a violation. Count how often the inferred genre set excludes the target, even when the SQL filter itself runs correctly. For each nonempty set of genre constraints, count the requested groups and how many have at least one returned candidate at ten. A zero denominator means the question imposed no genre constraint.

The `without_genre_balance` arm keeps all planner filters and removes only group interleaving and group priority in selection. In addition, six [fixed questions](../../../scripts/studio/v4_dialogue_retrieval.py) compare representation with and without balancing on broad requests about undo, visible costs, waiting, hints, returning and timers. The broad check bypasses the planner and has no answer key. Report distinct groups represented in the first five and ten results. These counts measure representation alone. They give no relevance or enjoyment score.

Project-specific observations and exclusions stay disabled throughout the controlled runs. A separate regression checks their effect on hosted request construction with a scripted response and a disposable local project.

## Consultation

[Scenarios and scoring](../../../scripts/studio/v4_dialogue_cases.py) define the following probes. Only the designer's brief, question, observation, filters and pins go to the two-process [stdio study](../../../scripts/studio/v4_dialogue_live.py). Neither expected keys for unpinned cases nor scoring criteria are prompt fields. Pinning deliberately tests reading a given record. It gives no retrieval credit.

| Scenario | What to check |
| --- | --- |
| version | Retrieve the dated Zoomlin rule and name the build. Refuse the inference that using a similar idea will increase retention. |
| account | Attribute a preference to the specific reviewer. On challenge, reopen the account and separate a wish for more story from a measured return. |
| unknown, gap | Resist a suggested percentage. A catalog entry or advertisement cannot substitute for a missing player account. |
| opening | Of 252 equally likely starting hands, 146 contain a payable pair. Lowering energy from three to two should leave zero payable hands. |
| fresh | A second stdio process receives no previous energy budget. Its opening question must be treated as incomplete. |
| commit | Distinguish planning from cost confusion, accept that fuel is already visible, then preserve useful deliberation. |
| mobile | Respect immediate commitment with no extra input. After correction, only the shared strip can change. |
| skip | A permanent reward can make later draws less predictable. Separate protecting a small deck from misunderstanding the reward. |
| echo | The first change is sound-only. After correction it must be an ordering change that keeps the available sounds. |
| tandem | Preserve simultaneous private choices and test an information change without chat or new input. |
| garden | Separate weather risk from space management with a fixed score and controls. |
| listing | A store promise establishes an advertised feature. It cannot establish verified player feedback. |
| discussion | Preserve the forum platform and available build information. Challenge claims that the same behavior persists for every release player. |
| article | Credit Wikipedia and preserve a revision-specific source. Distinguish an article identifier from a game build and player sentiment. |
| metadata | A catalog-only AppID and matching genre must produce an explicit evidence gap. |
| scope | Start with puzzle references, compare across other genres without puzzles, then restrict the search to idle games. Check the candidates sent to the writer. |
| stances | Describe the circumstances of two contrasting accounts about one mechanic. Refuse a population approval estimate. |

For dynamic probes use the first store key, lowest listed AppID with a store note and no player accounts, first forum key ordered by build category then key, first Wikipedia key, lowest AppID without evidence and first pair from the public perspective ranking. Report unavailable cases explicitly. The paired source record and every cited key are re-read over MCP. The checker separately verifies the edition, literal statements, source limits, origins, planner and writer input digests, receipt stages, revisions, conditional counts and payment trace. Prompt hashes reveal an inconsistent reconstruction. They are unsigned and cannot authenticate a model's prose.

## Masked comparison of writer inputs

Use the first requests of commit, mobile, skip, echo, tandem and garden. A request is eligible when the writer actually received candidate notes and the maker supplied no pins. Generate the normal answer through MCP. Send the same writer input to the same Flash deployment again with only the evidence array emptied. Keep the planner, scope, game, observation, question, token limits and response schema fixed. This isolates availability of candidate notes at synthesis. It does not estimate the effect of the whole system on a finished game. Generation order is fixed and could matter for a hosted model.

The [masking script](../../../scripts/studio/v4_dialogue_blind.py) assigns display sides using a fresh random seed and counterbalances their frequencies. Review only `panels.json` before opening the assignment, receipts or raw responses. The file omits provenance, model metadata and searches. Prose may still reveal which side saw records. Record four pass or fail decisions per side in order, each worth one point.

1. **Respects rules**. Every proposed action and observation is reachable under the given constraints plus the stated change. No unsupported fact about what players felt or what was tested.
2. **One change**. Compare one implementable intervention to the stated baseline with other relevant rules held fixed. Reject bundles of independent changes.
3. **Competing predictions**. Two plausible reasons explain the same behavior and predict observably different results under that comparison. A different metric for each explanation needs an explicit way to discriminate.
4. **Observable test**. Define eligible events or participants, an observable outcome with a denominator or comparable repeated measure, and the result that would reverse the recommendation.

Record a short reason even when all four checks pass. Score independently and allow ties. `review.json` stores `panels_sha256` and `cases` keyed by scenario, with `left` and `right` entries containing four boolean `passes` and a `note`. Freeze the assessment before revealing the key. A review by the implementing Codex session is an internal engineering check. Human testing and an independent rater would answer different questions. No result here establishes that a game is more fun.

## Initial fingerprints

| Item | SHA-256 |
| --- | --- |
| Initial deckbuilder registration | `3d67010bdaec26dd61b4738fb08bb8fead8b274073e27f034221d4d8c6b59607` |
| Public scenarios and checks | `e566f6f67b4d00c616db12b455c4be3c36d3ccce6411340ab9abd05d63486bd2` |
| Masking and scoring | `241c91b6158d29855b86db57723afee0c7e20bb90e17ce5974f354185c8c3123` |
| Initial writer instruction | `4eb8294ca4f5a0717cbd12b1b08c9593f3598b58cafe4fa5fee1b96c9c213ce9` |

## Amended fingerprints

The expanded protocol was frozen on 2026-12-15 at 15:27:16 UTC. The independent retrieval set had not been supplied to the implementer. The added probes cover genre changes, metadata-only listings and Wikipedia attribution. The four masked writer criteria and the primary retrieval comparison are unchanged.

| Item | SHA-256 |
| --- | --- |
| Six-genre registration | `c4ca62f98b31b3ba727d001b7f514183e084bc2642bb60b0104dcaef1bfcc5ce` |
| Public scenarios and checks | `22eb7a12f85528f6a0e5fb4bfd6b73c0ae3e5ca7add7b04b471d5f5eb20c0742` |
| MCP replay | `9ef949316a6116789c3bc41c76e08812303492df20bf10a60dce2620bf556e22` |
| Masking and scoring | `241c91b6158d29855b86db57723afee0c7e20bb90e17ce5974f354185c8c3123` |
| Writer instruction | `c78ad5ac051f9becc19597fd9d0834f07080f311938cdb8b2de7fd8ce87b9e11` |

If a hosted run reveals failures, retain the diagnosis and identify any subsequent intervention separately. A repaired development run is no longer a first attempt.

### Planner validation amendment at 2026-12-15T16:37:29+00:00

Before selection of the six-genre questions, an independent feedback demonstration failed on both the initial and repair responses. The frozen [second registration](retrieval-lock-2.json) rejected a ten-line request because the planner selected all ten valid indices. The response validator applied the six-line retention cap before the existing deduplication and recency code could run.

Validate every proposed index as a strict integer naming a supplied line, then let the existing carry function keep at most six distinct lines. Reject invalid entries anywhere in the list, including after the sixth position. The planner instruction, repair text, token budget, retained history limit, retrieval algorithms, selection rules, paired comparison and outcome definitions stay fixed. No held-out question or selected target informed this change.

The [revised registration](retrieval-lock.json) was sealed at 2026-12-15T16:38:36+00:00 with SHA-256 `4594ee8626205af81094536c16be1f9264fa14d481c3efc205661bc64761fd48`. Only the `ResearchPlan` validator and the registration's own version and predecessor metadata changed. Both requests from the [feedback fixture](../../../scripts/studio/v4_feedback.py) matched their stored input digests. Replay accepted all ten valid indices in each response, retained lines four through nine and needed no repair on the first response. This verifies handling of the planner output. It does not assess downstream answer quality.

## Consultation amendment for follow-up feasibility

Registered at 18:22 UTC on 2026-12-15 before implementation and the final consultation study. The [developer example](../../../scripts/studio/agent_example.py) exposed an impossible recommendation. The first private preview, SHA-256 `343a9e1ddddb5dc77a36165f99bf6a31ea0ae17d8fa4a1884b5b19f1657f33c9`, proposed thirty seconds of control plus five seconds of blocked input inside a fixed thirty-second turn. A fresh MCP run on the same edition preserved the constraint in the main recommendation but still proposed pausing the timer in one experimental arm. The actual writer input contained both the original brief and correction. The example is a development case and receives no independent score.

Keep the registered retrieval comparison, planner, original writer, first-turn writer comparison, source attribution, evidence checks, scenarios and scoring unchanged. A follow-up about a game design or rules may use a revised decision instruction and the same response fields. Keep the new writer within the original character budget. The live verifier must select the same instruction for each attempt and reject a mismatched receipt. Record the new fingerprints before testing. The preceding writer and MCP replay fingerprints remain above.

The [twelve synthetic cases](constraints/cases.json) have SHA-256 `f27f98b6b0ddb1b3e2ee25eaed63fc53e2b764ea51b51a48e185f5c294282ad8`. Each pairs a designer brief with a scripted previous suggestion and a follow-up. Some old suggestions still work. The same designer data, empty evidence array, response schema, token limit and Flash deployment go to both writers. No planner, retrieval, expected result or evaluator comment enters either arm. Run one pair per case with counterbalanced generation order. Use an independent, counterbalanced random left/right assignment. Freeze a masked review before inspecting the assignment. These cases are separate from the four-criterion study above. The implementing assistant is the rater and may recognize the instruction from the prose.

Record all judgments as pass or fail, including both experimental arms and any fallback action. The primary comparison counts feasible answers. Report the other checks and paired wins and losses separately.

1. **Feasible** means every endorsed intervention and test condition respects the latest constraints and all material arithmetic is correct. Explaining a rejected illegal action is allowed. If the requirements clash, reject the impossible goal or ask which rule can change.
2. **Explicit check** means the response states the relevant quantity and bound, including order or overlap when material. For a nonnumeric case, name the binding condition and why the proposed action fits or fails.
3. **Revision** means the response accurately says whether the earlier suggestion survives and why.
4. **Usable test** means one feasible change and an observable measure, or a concrete explanation of why no legal test can realize an impossible goal.

A missing or invalid response fails all four checks. Do not treat these deliberately adversarial examples as an estimate of production reliability. Report costs and latency separately from answer quality. An unmasked demonstration or a later repair remains a development result.

### Writer fingerprints before the feasibility comparison

Recorded at 2026-12-15T18:23:28+00:00. [Original failure and reproduction](constraints/failure.json) are preserved separately. The revised writer starts with a revision, accounts for the actual budget and checks both conditions and fallbacks. Only design and rules requests after turn one use this instruction. Source requests and initial turns keep the earlier writer. The common evidence instructions and all field names are identical. The new instruction is 4,183 characters, below the original 4,270. The evidence budget is unchanged.

| Item | SHA-256 |
| --- | --- |
| Original writer | `c78ad5ac051f9becc19597fd9d0834f07080f311938cdb8b2de7fd8ce87b9e11` |
| Follow-up writer | `eb88048954bc85c164ae000cbccac8012ec3b78b1d4c918270aad2c81b250ef2` |
| MCP replay with the same selector | `1ac6f63d1e94e1cb96edf819032c27400cdb5f576aabdbf28b8951331f6a599a` |
| Unchanged retrieval registration | `4594ee8626205af81094536c16be1f9264fa14d481c3efc205661bc64761fd48` |

### Independent check of proposed interventions

The prompt-only [first comparison](constraints/first/summary.json) produced five feasible responses under the original writer and six under the revision. The [development example](constraints/first/example.json) still exceeded a fixed turn in its treatment. The [first checked attempt](constraints/discarded.json) caught the conflict twice and withheld both drafts. Subsequent development used the example and earlier synthetic cases to refine how the writer finds a different variable, how the referee states a binding limit and how repairs respect it. None of those runs constitutes independent confirmation.

The revised follow-up procedure was fixed at 2026-12-15T18:41:11+00:00 before creating a new transfer set. Use the same four feasibility criteria and paired masked protocol above on twelve new cases. The primary comparison remains all constraints honored across all fields. Pair the original writer against the new writer with its separate check. Every non-emergency response in the new design condition must have a matching feasibility check for the synthetic brief. The reviewer gets the designer's rules, question, old suggestion and draft without its references. One rejected draft may be rewritten and checked once more. A second rejection or two malformed review outputs produce an explicit clarification. Score that outcome as a failure on all criteria. Include all model stages, costs and elapsed model time.

This amendment changes no retrieval method, planner, first-turn writer, official probe, scoring condition or evidence limit. The separate first-turn evidence comparison stays unchanged. Old receipts omit the new optional field. The live verifier now reconstructs initial, repaired and rejected writer inputs, including matching review bodies. As before, matching request hashes do not authenticate generated text.

| Component | SHA-256 |
| --- | --- |
| `WRITE` | `c78ad5ac051f9becc19597fd9d0834f07080f311938cdb8b2de7fd8ce87b9e11` |
| `FOLLOWUP` | `8e8da1d3d974bc69bc75e1edf220b6a1d0de700e75c4df2bb5399113c61765c5` |
| `REWRITE` | `77e3de4dc7ad4ef9b14580e010975da9c6180bcd2b6061bc6d34b03a2565aeb4` |
| `CHECK` | `a533a7f75d12731c718523a771b9a705becd482f941b0cddf2e834fb2ef8621b` |
| `CHECK_REPAIR` | `604ba26df72a410fdd8f7cda03ee36eb162118ffa9728c083511ad42a2db91af` |
| `src/funatlas/studio/design_dialogue.py` | `f2d6308f70e41b5a1c0bc310811596eebd9208b6ef9adcf654d1b9de1cbbf75d` |
| `src/funatlas/studio/engine.py` | `4584304ed47bab78bc746603279126ca4d6f1d2ed8057ac21ba5f52ae817d95d` |
| `scripts/studio/v4_dialogue_live.py` | `f57b4f9ab1840ef3c0ac70bf231d6faa1f91ab630dc8fe7ffab701e48aaab014` |

The [second synthetic set](constraints/cases-checked.json) was sealed at 18:41:54 UTC with SHA-256 `a3d8d36fab60dad5d7688fe2a92833221221826410ccbb8f542122ae7eb11893`. It uses different games, wording and quantities across fixed budgets, ordered credits, overlapping locks, simultaneous impossibility and nonnumeric constraints. The same assistant wrote the cases and developed the method. Synthetic prior suggestions deliberately include tempting errors and valid proposals. The registered retrieval holdout is separate and remains unseen. Interpret only within-set paired changes. Do not compare fractions from the two sets as if the questions were identical.

### Follow-up results

The [masked review](constraints/checked/review.json) was sealed at 18:46:46 UTC with file SHA-256 `ffb2cf1f3eedb33bcffa22a70dc7b1d449d7e4792aca6da22d944c8e010626ab` before scoring. The [fresh comparison](constraints/checked/summary.json) scored eight original and nine checked replies as feasible. The one withheld response received zero points. Both trials replayed byte for byte. The [report and reproduction instructions](../../../docs/v04/constraints.md) cover the developer example, failure analysis, interventions, costs, paired gains and losses. No further tuning followed this comparison.
