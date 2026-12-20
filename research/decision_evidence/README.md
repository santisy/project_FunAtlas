# FunAtlas Decision Lab

**Technical note · 17 December 2026 · Frozen v0.5 data · Experimental profile**

Two [*Rusty's Retirement* players](links/README.md#a-worked-example) described different experiences with automatic sowing. One had time to plan. The other could finish by leaving the game running. A developer working on a different farm game might ask the following question.

> “If the game takes over planting, what can the player still decide that changes the harvest?”

The player reports motivate the question. The [farm exercise](outcomes/README.md) uses invented crops and yields to show how a developer could test it.

[Run the local MCP profile](lab/README.md) · [Inspect paired accounts](links/README.md) · [Trace a review](review_context/README.md) · [Understand a replay](questions/README.md) · [Compare outcomes](outcomes/README.md) · [Explain a loss](timing/README.md) · [Plan another replay](probes/README.md) · [Reuse a history](memory/README.md) · [Check a claim](certificates/README.md) · [Reproduce the tables](START-HERE.md)

## Engineering decision

On 17 December we kept the existing engine, paused further collection and large paid batches, and made these tests available in a separate research profile. Asking a model to reread a shortlist found more relevant sources. The [advice comparison](#the-broad-search-and-second-advice-test) did not show a reliable gain in recommendation quality.

| Question | Result | Limit |
|---|---|---|
| Can the system find a relevant interaction? | The first result matched 14 of 216 synthetic briefs. After a model reread the shortlist, its choice matched 49. Net +16.20 percentage points, 95% batch interval +10.19 to +22.69. | A secondary comparison on known tasks. Relevance alone can favor a bad design. |
| Did the selected source improve a proposal? | Across the same 216 assignments, the model using the source beat its unaided counterpart 34 times and lost 30 times. Net +1.85 points, interval −6.48 to +9.26. | 152 unresolved. The rule and improvement gates both failed. |
| Did checking scope improve claim verification? | All three claims correct on 78 → 94 of 144 titles. The replication yielded 65 → 67 of 120 different titles. | The initial improvement failed to replicate. |
| Can a caller inspect a relation? | 140 reviewed links across 62 games. Both sides have individual evidence and can be disputed. | No inference about shared versions, exposure or player prevalence. |
| Can a follow-up distinguish two design states? | In recorded charts, a menu and three counters resolved 1,857 of 1,976 decisions. Adding the previous action resolved 1,974. | Fixed finite tables. The shortcut makes errors on another build. |
| Can project observations accumulate? | Among 2,103 losses new to both methods, minimum edits proved within 16 more starts rose from 1,075 to 1,405 with history. | Most gains came from the two noodle scenarios. Measurements expire with the brief or process. |

The new observations do not authorize automatic claims about enjoyment. The earlier [804-request evaluation](../../docs/v05/engine-decision.md) used a different task and reference budget. The two studies cannot be combined into a trend or a gain over the deployed engine. No earlier protected questions, answers or labels were opened as inputs to this study.

## 1. What counts as evidence?

Keep four layers separate.

1. **Source.** A rule summary records a procedure. A developer announcement records a historical change. A player account gives one reported experience. Preserve document identity, UTF-8 interval, date, wording limits, role and unresolved versions.
2. **Connection.** A named interaction links separately supported statements. The connection may fail even when both individual statements are faithful. Preserve contrary accounts, conditions and withdrawals.
3. **Proposal.** The maker supplies the analogy, its limits, the expected local effect and a result that would reverse the proposal. The agent's reasoning never becomes a fact about the reference game.
4. **Observation.** A local predicate or a fully specified action tree can refute a rule interpretation. Record the build, input, units, trigger, provenance, missing branches and a witness. A check on invented data stays hypothetical.

A challenge withholds the dependent proposal in this process. A changed brief invalidates earlier tests in this research profile. Neither mechanism writes an objection or a new rule into the shared dataset. The [project feedback workflow](https://github.com/santisy/project_FunAtlas/blob/1cdeca1301c337be0721382be0194eb655cef9a7/docs/v04/feedback.md) has its own operator review. No self-training, durable project learning or automatic cross-project promotion was enabled here.

### Source inventory

This study used the [v0.5 edition](../../docs/v05/overview.md) at the 15 December cutoff. The [census](evidence/census.json) counts 7,300 catalog titles and 5,155 with any record. The historical input column below refers to that release. Archives later reached 981,295 review texts. The additional 435,617 did not enter this index.

| Channel | Historical input | Indexed statements | Titles with statements |
|---|---:|---:|---:|
| Steam review | 545,678 distinct texts within games | 16,365 | 4,573 |
| Public discussion | 2,740 posts | 205 | 85 |
| Developer announcement | 100,022 items | 2,346 | 1,263 |
| Wikipedia | 266 articles | 481 | 206 |
| Store | Earlier study | 717 | 678 |

Statements and documents are different units. Sampling, multiple process waves, source checks, duplicate exclusion and review all matter. Dividing 16,365 by 545,678 would not give a classifier acceptance rate. For example, the original queue held 252,836 passages. The production batches for the subsequent v0.5 review addition examined 52,952, including controls, retaining 2,517. Some draws overlap. See [the original accounting](../../docs/v05/overview.md).

Exclude listings for maker evidence. [Archive verification](evidence/integrity.json) resolved 19,396 of 19,397 digests and exact spans. One announcement, `obelisk-patch05-b`, lacked a matching archive input. One historical candidate pool included it. The lab excluded it and 472 other statements during screening. Its frozen selection contains 18,924 entries, with 16,155 player reports, 2,307 developer notes and 462 rules. The [later FunAtlas library](https://github.com/santisy/project_FunAtlas/blob/main/research/companion/quality.md#losses-and-checks) admitted 405 of those player reports after separate review, bringing the searchable count to 19,329. All results here use the earlier study inputs. Search metadata and an attestation to file identity cannot independently establish meaning.

### Did the original review contain more?

The [review audit](review_context/README.md) revisited 1,663 Steam reviews already represented in a same-game rule and player study. After a further screen, 1,171 reviews contributed 14,497 passages outside their cited excerpts. No extra document was collected. The query is a known game rule. This test leaves open what a maker would ask or whether a classifier had rejected useful documents.

Among 150 games with a rule missing a repeated match in the earlier summary reading, compare two ways to supplement a first excerpt. A second review's cited passage yielded 22 matches in total. Searching other passages of the same game's eligible reviews with BM25 and E5 fusion gave 35. The 16 gains and three losses give +8.67 points [3.33, 14.67], Holm-adjusted sign p .0133. Only 97 games offered a second review. Among those, the counts were 16 and 24, unadjusted p .0574. In the separate group of 72 titles with earlier matches, the same comparison favored another original excerpt, 52 versus 49. The groups share 41 titles.

Further checks of source support and detailed correspondence reduced 35 to 28. Only five matched the central interaction and its defining condition. The equivalent lexical counts were 34, 29 and six. Of 19 matches in the original first excerpts, 12 details were already in the published summaries. Six had been omitted in summarization. One did not stand up to inspection. The same Codex reader can change its interpretation across readings. These [six retrospective examples](evidence/review-examples.json) stay out of the casebook. They motivate retaining exact source locations and checking disagreement before recapturing data or adopting a more costly index.

## 2. What was tested?

The [source pilot](../design_knowledge/README.md) used the full historical snapshot, including store entries. It found conditions and developer goals omitted from summaries. It informed the [initial protocol](protocol.md), [source reading](reading.md) and [pair scoring](comparison.md). The [first component plan](transfer/plan.md), [replication and discovery plan](transfer/followup.md) and [second advice comparison](transfer/outcomes.md) follow in that order. These are local commitments to methods and assigned inputs, including [78 sealed steps](evidence/commitments.json). There is no third-party registration or trusted timestamp service.

**Population.** The writer drafted the main questions without access to the library. Each of 36 batches requested one fictional brief per group across arcade, deckbuilding, idle, management, puzzle and tabletop. All 216 slots count, including six empty slots from one invalid batch. An overlap screen against earlier fingerprints found no disqualifying match among the 210 remaining prompts. It cannot exclude repeated themes, memorized facts or related generation patterns. Anchor-authored probes and related diagnostics have separate denominators.

**Evaluation.** The same pinned DeepSeek Flash deployment wrote briefs, made proposals and judged pairs in different stateless calls. Every proposal included an edit, rationale and local test. A pair judge saw the request and those fields, with explicit method and attribution hidden. Two orders must agree, and an answer flagged for a rule violation by either ballot cannot win. Only both ballots flagging the same arm counts as a confirmed violation for comparison. Identity, unsafe wins, ties, reversals and missing assignments stay unresolved. Identical visible proposals count as completed pairs. Shared model preferences, recognition from wording and order sensitivity remain possible. Second readings by Codex are cross-checks without human ground truth.

**Decision rule.** Net preference is (wins − losses) / all assigned slots. The locally committed thresholds were +10 percentage points against every control, positive lower 95% bounds resampling writing batches and source titles separately, Holm-adjusted two-sided sign p below .05 within each experiment, at least 95% completed, at least 30 distinct source games and no increase in confirmed violations against the designated baseline. Intervals use 10,000 whole-cluster draws with seed 1702. An absent source gets its own singleton. Sign tests under shared models and clusters should be read as sensitivity checks. See [scoring](metrics.py), [row-level summaries](evidence/results.json) and [portable reconstruction](replay.py).

### Source depth and the first ablation

In 319 updates from different games, including 199 selected for cues and 120 ordinary records, the automated support screen retained 23 additions from the exact excerpt and 43 with up to 280 adjacent characters per side. There were 22 gains and two losses. A separate set of 48 titles supported development. A [masked reading of 96](evidence/context-sample.json) identified 18 opportunities. It supported four of five proposed span additions and eight of twelve wider additions, rejecting two and holding two in the latter.

After decision scoring, a [review of all 43](context.json) kept 24 for the lab, 17 stated intentions, four boundaries and three prior values. Eleven were rejected and eight held. A stated motive leaves the actual effect unknown. A preview-branch restriction in [MMORPG Tycoon 2](https://store.steampowered.com/news/app/486860/view/1792116353253123) sat far outside the short window. In [Areteion](https://store.steampowered.com/news/app/4097640/view/1839041357036595), offering a board card worth 50 Arete costs another 50. The example reduces the total by 100. The [review notes](annotations/context-decisions.tsv) preserve objections. A separate [format check](formatting/README.md) recovered 132 complete windows using bare paragraph tags. Ten subsequent illustrations cleared a scope check. None was inserted into the scored experiment.

For the actual comparison, 16 of the automatic 43 lacked another change in the same game. Six more lacked an acceptable distinct control. Only 21 titles could be used and 20 appeared on primary tasks. The control word gap had median one. Seven of the 21 controls were still loosely related. Only 13 of 210 natural briefs surfaced an eligible addition in the unrestricted first eight. Even with favorable assignment, the extended arm had 185 weak and two direct fit judgments. Only 14 proposals were judged to use the extra premise faithfully. This is a limit of this treatment and task mix.

| Comparison on 216 slots each | Wins | Losses | Unresolved | Net pp | 95% by batch, pp | Adjusted p |
|---|---:|---:|---:|---:|---:|---:|
| Additional context vs original announcement | 40 | 45 | 131 | −2.31 | −10.65 to +6.48 | 1 |
| Additional context vs matched additional statement | 50 | 51 | 115 | −0.46 | −8.80 to +7.87 | 1 |
| Additional context vs unaided | 53 | 42 | 121 | +5.09 | −4.17 to +13.89 | .915 |
| Selected source vs unaided | 34 | 30 | 152 | +1.85 | −6.48 to +9.26 | 1 |
| Selected source vs first result | 46 | 42 | 128 | +1.85 | −6.94 to +10.65 | 1 |

The first three rows compare four conditions on 210 valid briefs. We also ran the four conditions on 21 separate prompts based on selected sources. That gives 4 × (210 + 21) = 924 proposals. For those 21 prompts the win/loss/unresolved counts were 5/3/13 against original, 9/3/9 against the matched extra and 4/1/16 against unaided. This source-assisted diagnostic has too few titles. A second reader graded 36 masked primary pairs. Both readers were decisive on 12 and agreed on five. [Assignments](evidence/context-pairs.json) · [Ballots](evidence/context-ballots.json) · [Control review](evidence/matched-controls.json)

### Retrieval and interpretation

Repeated failure of expanded context suggested two different interventions. Retrieve by the present interaction, and check whether a statement actually supports a proposed claim. We kept the two tests separate. The [first comparison](evidence/components.json) and [follow-up](evidence/followup.json) each had three named endpoints with Holm correction within that family. A component needed at least +10 points, a positive lower bound and adjusted p below .05, with extra safety checks for approval errors.

| Endpoint | Base | Test | Difference in pp, 95% cluster interval | Adjusted p |
|---|---:|---:|---|---:|
| R · target update in eight results, expanded index | 100/240 | 112/240 | +5.00 [0.83, 9.17] | .0714 |
| N · direct update fit after a 12-item reread | 4/216 | 8/216 | +1.85 [−0.93, 5.09] | .344 |
| C · three claims right, explicit scope check | 78/144 | 94/144 | +11.11 [5.54, 17.36] | .00257 |
| A · repeat C on other titles | 65/120 | 67/120 | +1.67 [−6.67, 10.00] | 1 |
| B · avoid treating an open claim as a conflict | 110/120 | 113/120 | +2.50 [0, 5.83] | .75 |
| F · planned query after the full-library reread | 49/216 | 52/216 | +1.39 [−3.72, 6.94] | 1 |

* **R** used one target change per title shown to the question author. Eight failed positions count as misses. With the same cutoff of eight results, BM25 recovered 90 targets, E5 63, reciprocal rank fusion 100, a generated interaction index 109 and the combination of four lists 112. A mixed update and player search found 71. A reader choosing one candidate from 12 found 76 literal and 80 expanded targets. Any good alternative to the intended target still counts as a miss in R.
* **C** used different titles. A Codex reader marked each claim supported, contradicted or open using only the named statement. A structured check of actor, condition, direction and timing raised correct claims from 357 to 381 of 432. Seventy-two claims were verbatim. On 360 nonidentical claims the gain shrank to 302 → 309. The disjoint developer replication gave 292 → 301 of 360 claims. Extra stress checks gave 82 → 86 of 108 on player accounts and 50 → 62 of 71 scorable wiki claims. A co-existence prompt in B reduced false conflict decisions on open claims from 11 to seven, while increasing false approvals from 40 to 46. A passed check cannot certify a rule.
* **N** used a narrow update-only pool. **F** searched all 19,397 non-store statements. A change in corpus also changed the fit criterion for other roles. We do not estimate the isolated value of adding player data by subtracting N from F. In each pool a role-specific statement is evidence. A synthetic query, generated index field or model analogy is never citable evidence.

### The broad search and second advice test

For a literal brief, combine SQLite FTS5 BM25 and a pinned multilingual E5 query using equal reciprocal rank fusion with constant 60. The [reader](transfer/full_select.py) gets up to 16 screened results with explicit roles, shuffled independently of their rank. It may choose one or abstain. The [fit judge](transfer/full_fit.py) counts a direct match only when two passes both find the same interaction or resource with a comparable design pressure or failure. The evidence should change a concrete decision or supply a boundary to test. A category match alone cannot qualify.

| Discovery group | Assigned | First result | Reread | Planned query and reread |
|---|---:|---:|---:|---:|
| Arcade | 36 | 1 | 6 | 8 |
| Deckbuilding | 36 | 1 | 6 | 8 |
| Idle | 36 | 5 | 21 | 21 |
| Management | 36 | 2 | 3 | 4 |
| Puzzle | 36 | 4 | 10 | 9 |
| Tabletop | 36 | 1 | 3 | 2 |
| All | 216 | 14 | 49 | 52 |

The table counts briefs with a direct match. Compared with taking the first result, rereading gained 43 matches and lost eight. The remaining 165 assignments were unchanged. Of the 49 direct selections, 42 were player statements, six developer updates and one a rule. They came from 38 distinct records in 37 games. On 104 intact prompts outside the early readings, the literal and planned rereads both found 26 direct matches. A separate Codex judgment on 70 briefs found the same direction, 17 → 27. Out of 208 unique assessed pairs across methods, both called 27 direct, Codex alone 59 and the two-pass Flash test alone five. For 72 generated analogies, 43 had sufficient support, 28 were unclear and one overreached. None of the generated analogies went to the decision writer.

The maker received a released statement and role, or worked unaided. Both controls used the same brief and output format. A withdrawal reused the unaided proposal without another sample. The selected route returned a source on 145, abstained on 65 and lacked a question on six. One [interrupted generation](transfer/transport.md) stayed missing in both comparisons. The 152 unresolved outcomes against unaided comprised 67 order disagreements, 65 identical answers, 13 stable ties and seven missing. Among the 67, the judge chose the first position twice on 38, the second twice on seven and switched to or from a tie on 22. Across controls a second reader graded 60 masked pairs. Both picked winners on 20 and agreed on 16.

Confirmed flags were three versus zero against unaided and two versus zero against the first hit, across four distinct requests. They are judgments. The later [four formalizations](lab/examples.json) were constructed for debugging. They never rescore the original proposals. Even on 49 already known direct picks, there were eight wins, ten losses and 31 unresolved versus unaided. Of the 145 selected slots, the separate fidelity check counted 110 faithful, 17 unused and 18 unscored. Only 57 proposals were judged to use the source materially. [Pair outcomes](evidence/decisions.json) · [Both orders](evidence/decision-ballots.json) · [Role selection](evidence/selector.json)

### Would stricter filtering help?

A [fixed-answer replay](selection/README.md) kept a source only when the original and rewritten queries led to the same selected record. Other cases fell back to the existing unaided response. The share of direct matches rose from 33.8% (49/145) to 60.7% (17/28). The policy removed 20 losses and 29 wins. Net preference on all 216 slots became −2.31 points, a change of −4.17 [−10.65, +2.31]. All three rule flags remained. The +10 point threshold needs at least 22 wins above losses. Even if we could anticipate the outcomes and retain only the wins among the 49 direct selections, those eight wins would amount to +3.70 points. New advice or a new question population would need a separate test.

### Could the source be influencing a decision without improving it?

A [post hoc contribution study](influence.md) compared the actual and a different unused reference from the same retrieval results, preferably of the same role. The selected and unaided proposals were both scored against both sources. Of 65 briefs outside three earlier readings, 21 were abstentions and one had been exposed during the rule review. A masked reader judged all 43 remaining pairs. The actual source had a useful match in 14 selected answers versus four unaided. The comparison source matched one in each. The difference between margins was +23.26 points [9.09, 39.02], with 11 gains, one loss and 31 neutral. Only seven pairs changed the intervention itself. The other 36 differed in a parameter or test.

A stricter exclusion left 17 pairs, with a difference of +17.65 [−5.88, 41.18]. Three-word overlap across 144 complete pairs gave five versus two actual matches and two versus two unused ones. The [results](evidence/contribution.json) are consistent with some transfer. The reader knew the larger project. The unused reference was never randomly assigned to the writer. Neither a recognizable idea nor a positive small slice establishes better advice.

## 3. A practical profile

The research tools use the [two-channel contract](lab/contract.md). They can run with no model and no network. The client can opt into local dense retrieval. A separate flag exposes a paid selector for explicitly public questions. It cannot see a private brief or any session history unless a caller copies those into the public field. It returns only a released locator or an abstention.

| Exercise | Reproducible observation | Boundary |
|---|---|---|
| [Startup time](lab/startup.md) | After one local build, median time to a first result across five pairs of fresh MCP sessions fell from 10.76 to 4.98 seconds. | Preparation took 10.41 seconds. Same lexical results across 265 checks. No change to the hybrid selector. |
| [Rule and player links](links/README.md) | 4,091 possible pairs, 184 twice-matched experiences, 160 supported on both sides, 140 admitted | 80 rules and 135 accounts. One reader performed repeated checks. |
| [Rule, report and announcement](triads/README.md) | 331 possible triples, 36 with word overlap, one candidate, none fully supported | A 2017 report cannot establish reception of a 2026 update. |
| [Farm test](evidence/mcp-linked.json) | Immediate replanting violates crop preservation and the minimum number of plans. A revised example passes locally. | One challenged source withholds the proposal. Different plans could still produce the same harvest. |
| [Recorded Sky Post run](evidence/browser.json) | 972 endings, 1,466 recorded prefixes, 8,220 checks with no discrepancy | Two opening variants of one local build. The observations cover only the inspected rules. |
| [Ask a follow-up](questions/README.md) | Asking adaptively needed 3,067 questions for three fields, saving 177 against the best fixed order per table | On a different revision the three-field lookup was wrong on 46 of 409 answered positions out of 988. |
| [Check for a trade-off](outcomes/README.md) | On the same 1,976 decisions, 1,361 splits with all endings, 448 with deliveries only, zero if no credit for surplus distance on a delivery | Only delivery at 22 km is established. Remaining fuel and extra distance are proposed objectives. |
| [Diagnose a loss](timing/README.md) | In each of two fixed five-button puzzles, 904 of 994 losses were already irreversible before the last input | A losing sequence has no player probability. The rules and orders differ. |

**Playtest details.** The black-box browser driver used controls and visible output. No game source inspection or real voting. It traversed 1,428 flights and 36 free card choices, and compared 5,338 repeated prefixes. Deliberately damaged observations produced all 8,220 expected breaches and all 8,220 incomplete results in separate copies. Seventeen of 456 forward hints depended on the intervening free choice. The stated values agreed when the relevant card was available. There were 198 and 236 successful endings out of 486 paths under each opening. There is no player probability distribution over these endings.

With the +5 Express opening and button history `1–3–2–2` the caller needs 9 km in two flights. Sun Sail gives four immediately and finishes at most at 21. Fuel Stop gives two and lets Bolt finish at 23. A winning continuation shows possibility, never certainty. On a separate revision six histories show the same menu, 16 km, four fuel and one flight. The previous action distinguishes three closed histories from three where Glide delivers. Even that extra fact fails on a later revision and weather setting. See the [plans](lab/paths-plan.md), [route receipts](evidence/paths.json) and [ambiguity examples](evidence/history.json).

**Independent calculations.** An oracle checked 10,129 question steps across 1,716 distinct requests. Synthetic differential checks used 1,000 path trees and 512 clarification trees. [Damaged inputs](evidence/question-stress.json) stop at missing information. Separate real stdio clients tested status, stale references, ordered revisions, challenges and isolation. The lexical and hybrid profiles have 21 recorded calls each with eight deliberate errors. The linked and clarification runs have 20 and 18 calls with four and five deliberate errors. An expected error is a rejection test. Scripted clients made these calls. This study did not measure whether a coding agent would choose to call the service on its own.

**A useful failure report.** In a one-round browser test, the first two inputs of `22111` matter. With the neighbor rule, button 1 on move three fills two order items but leaves zero wins across the remaining 16 sequences. Either cat's order can still be met alone. Only `22441` wins from `22`, so changing just the third button still loses. Under the spoon rule the last possible recovery was one move earlier. The direct calculation and the runtime agree across all 3,020 terminal runs including the flight game, with 6,374 checks of the progress display at different horizons. The [local client](timing/walkthrough.py) reproduces a finding and confirms the win. The outcome and timing clients include 40 and 23 exchanges, of which 11 and seven respectively are deliberate rejections.

**Choosing what to try next.** The [replay planner](probes/README.md) starts with one loss. On 2,526 losses, button order found a win on 1,532 within 16 extra plays. It proved the latest possible change on just 38. Prioritizing that question proved 1,131. Targeting minimum changes instead proved 1,211, compared with 52 in button order. The goals had no common optimum on 480 losses. In four planned browser sessions from 22111, no win appeared within 32 extra plays. They still excluded all 16 endings below 221. Three of four later, deliberately selected sessions settled their goal. The eight sessions used 219 actual browser plays. The [plan](probes/plan.md) records the related work and limits.

**When to reuse an observation.** In the [sequential study](memory/README.md) both methods started empty, faced 3,020 incoming runs and reset every 32. Repeat from the same game, reset and goal, with up to 16 new starts per loss. On new paths for both methods, earlier observations gained 330 minimum-edit proofs out of 2,103 and 190 timing proofs out of 2,112. On the complete streams including every incoming run, starts fell from 30,668 to 26,689 and from 31,300 to 27,953 respectively. Reusing observations added about 1.9 ms of planner CPU per play saved in both comparisons. These are fixed tables with dependent paths. Changing the rules took away 29 of the 30 Spoon wins. The [separate browser test](memory/integration.md) verified 126 selected plays through MCP including rereads and withdrawal. The optional `--linked --series` profile provides 15 local tools. Conflicting measurements withdraw earlier answers, and a new brief clears the session history.

**What a maker can audit.** The [standalone verifier](certificates/README.md) checks a compact historical proof without a model, SDK or game tree. Across 1,497 timing answers, the median number of records for review fell from 132 available to five required. For 1,687 minimum-edit answers it fell from 158 to two. This saves review work. Initial exploration still counts. After changing scenarios, 153 timing examples retained both the old loss and its winning alternative. In **45 of those, a later repair was possible**. In a [selected example](certificates/switch.md), 33414 still loses and 33124 still wins. In Spoon, 33412 also wins. The player can wait until the final move. Replaying 26 routes under each rule in Chromium verified the distinction. A historical file cannot authenticate the caller's controls or certify that a later challenge was resolved.

## 4. Methods and costs

The design drew on [retrieval utility](https://aclanthology.org/2026.eacl-long.391/), [position sensitivity](https://aclanthology.org/2026.groundlm-1.61/), [ToolFuse](https://aclanthology.org/2026.realm-1.99/), [GameLogicBench](https://arxiv.org/abs/2609.21562), [interactive information gathering](https://arxiv.org/abs/2606.03135) and [MAC](https://aclanthology.org/2026.iwsds-1.1/). We adapted the ideas of separating usefulness from retrieval, changing item order, representing goals, checking transitions and asking decision-relevant questions. All implementations and effect estimates here are local.

The primary model was `deepseek-flash`, deployment `73542ed2c8053d571c85d712aa4ac397`, temperature zero and thinking disabled. E5 is a fixed CPU encoder only. Between 17:30 and 18:19 UTC on 17 December the [meter](evidence/usage.json) recorded 10,779 reservations, 10,778 returned usage records, 4,214,784 input tokens including 660,608 cache hits, and 550,407 output tokens. The [DeepSeek rates](https://api-docs.deepseek.com/zh-cn/quick_start/pricing) used here, in CNY per million tokens, were 1 for uncached input, 0.02 for cached input and 4 for output off peak. The corresponding peak amounts were 2, 0.04 and 8. Off-peak usage implies **CNY 5.76901616** for returned requests. One interrupted request retains a conservative CNY 0.007006 reservation. Peak-rate accounting including the reservation was CNY 11.54503832 of a local CNY 12 ceiling. The estimate covers this study only. It is separate from the provider invoice, agent subscription and earlier work.

**Privacy.** A public Steam announcement included a nickname in an acknowledgment. The earlier screen let it through in two DeepSeek extraction requests, one for each view. The research packet omits it. The tightened guard would flag 23 windows and block 31 of the earlier 895 source-bearing requests, including possible false positives. A public signature surfaced in a separate, later local reading. See the [incident description, safeguards and limitations](formatting/README.md). The additional readings used no separate model API. Treat all external text as untrusted and keep private prompts out of public inputs.

## 5. What to test next

Freeze independent projects before seeing the index. Compare unaided makers, source lookup alone and lookup plus local checks, matching build, task, reference art, time and tool budget. Ask for the first proposed edit before and after a challenge. Count verified new rule failures, unresolved checks, consequential choices and actual changes to an edit. Report coverage, time, token cost and failed sessions. Use fresh titles and a reviewer who has not seen the retrieval results. Separately, run blinded human comparisons only on playable builds that pass the same bug checks. A source can earn a place in a maker's workflow without a claim of improved enjoyment.

The [packet guide](START-HERE.md) gives offline commands. Public replay checks redacted per-task numbers and files. It cannot independently validate the semantics of withheld text, grades, or all original model inputs. A [separate 41-step run](private_replay.py) replayed the archived responses locally with provider access disabled and checked 78 commitments. The [HTML reader and print sources](viewer/README.md) give the inspection paths. This packet leaves upstream licenses and the project's undecided overall license unchanged.
