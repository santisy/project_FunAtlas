# When is a design change too late?

**FunAtlas 0.4** helps AI game makers find precedents, challenge design advice and test a change in a playable build. Its three parts are a versioned evidence collection, a conversational service over the Model Context Protocol (MCP) and a browser playtester with a replayable report.

In one game, a reviewer suggested showing the outcome of the final move. By then all four choices led to a loss. Two moves earlier the player could still win. The difference matters to a maker trying to decide where to intervene.

The makers used the study edition summarized below. Two later updates added **737 player accounts**. The updated service gave complete, supported answers to 23 of 25 questions written from the additions and **one of 20 questions written without seeing the collection**. The second exercise also yielded 12 supported partial answers. On separate design briefs the writer violated rules more often when it saw examples. We have no controlled human preference estimate. See [related work](related.md) for other approaches.

## The last useful decision

Two cats have different orders. Pick a card for one cat and its neighbor feeds the other. The cards then swap places. You have five choices to finish both orders. In an archived build of Midnight Noodle Club, a browser player lost on the fifth choice.

A **final-move preview** has an obvious appeal. It might teach the swap, reduce surprise or explain why the player lost. Could it also save this run?

| Point in the run | Check | Result |
| --- | --- | --- |
| Before move five | Replay every legal last click. | All four lose. |
| After the observed move three | Enumerate four choices at each of the two remaining moves. | All 16 continuations lose. |
| Before move three | Keep the first two clicks. Change the third and complete the game. | At least one continuation wins. |

For the goal of preserving a chance to win, the latest useful point on this path is move three. A designer could preview who receives each serving there. A different designer might prefer to let players discover the exchange through a safe mistake. Neither replay tells us how much players want help.

### What a game maker can ask next

> Keep the order and rules fixed. Does this suggestion arrive while I still have a choice that changes the result? Show one playable alternative and tell me what it cannot establish.

This reframes the question. The maker supplies the goal. FunAtlas can bring a comparable complaint, question the analogy and test a precise claim about the build. The maker can reject the advice. A complete losing trace can be more useful than a win if it locates the last decision that mattered.

The [original decision check](../v03/quick/report.md#check-the-third-decision) and the [new feedback pilot](../../eval/v04/feedback/pilot.json) use an earlier game. The new Sky Post comparisons are separate.

### When a rewrite creates a new error

In an [eight-case timing check](timing.md) a reader intercepted three claims that a late hint could still rescue the run. Five other drafts passed unchanged. A free-form rewrite corrected the timing in all three cases but introduced or preserved a separate rule error in two. One replacement claimed there were two legal buttons. We could press four.

The service now asks a narrower question when a recommendation conflicts with a verified recovery. It gives the last recoverable move and asks what the player can learn by then. This check needs a shared recovery receipt tied to the current project and evidence. It cannot certify an arbitrary claim pasted into chat.

## What counts as evidence

A game listing can identify a promising rule. A player's account can suggest how it felt under one set of conditions. A dated announcement can establish what a developer said changed. A gameplay article can describe an interaction. These sources answer different questions, even when they use the same name for an action.

### Breadth and depth

The sample starts with 1,244 Steam listings tagged Roguelike Deckbuilder. The five additional groups cover puzzles, management, idle games, arcade games and tabletop games. Each has 80 titles sampled more deeply and a larger discovery sample. Each Steam AppID belongs to one group. Games can have overlapping tags and mechanics.

The tag check illustrates why this matters. In the deckbuilder group, 570 listings met both operational criteria for a clear loop. Another 458 supplied partial evidence and 185 were unclear. The other 31 had missing, changed or unusable inputs or outputs. A listing can omit a rule that is present in the build. We keep these titles discoverable and [publish the uncertainty](catalog.md).

The base edition has 7,300 catalog titles and **15,487 searchable records**. Player accounts supply 13,316. Developer announcements supply 973, Wikipedia provides 481 gameplay rules and store descriptions contribute 717 leads. In the catalog, 2,751 titles have no retained design record.

| Discovery group | Titles | Player text available | At least 3 texts | At least 10 texts |
| --- | ---: | ---: | ---: | ---: |
| Deckbuilding | 1,244 | 734 | 484 | 229 |
| Puzzle | 1,244 | 844 | 189 | 6 |
| Management | 1,244 | 643 | 131 | 4 |
| Idle | 1,244 | 783 | 155 | 5 |
| Arcade | 1,244 | 670 | 111 | 5 |
| Tabletop | 1,080 | 425 | 69 | 2 |
| **Total** | **7,300** | **4,099** | **1,139** | **251** |

Depth is uneven. The deckbuilding group received a second pass over the same pages and accounts for 229 of the 251 titles with at least ten retained player texts. The [per-game audit](../../eval/v04/field/by-game.tsv) deduplicates texts by hash. It cannot count distinct authors.

### Where should the next review budget go?

We tried to fill gaps for titles that a maker could already discover. A stricter depth target requires **ten distinct Steam review texts spanning three mechanic topics**. It excludes forum posts. The denominator below is the 80-title sample in each of five additional groups. Another 227 deckbuilders already met this target.

| Group | Study edition | First update | Both updates |
| --- | ---: | ---: | ---: |
| Puzzle | 5 | 13 | 16 |
| Management | 4 | 13 | 29 |
| Idle | 3 | 11 | 25 |
| Arcade | 4 | 12 | 28 |
| Tabletop | 2 | 6 | 11 |
| **Total out of 400** | **18** | **55** | **109** |

With 1,600 passages each, [popularity sampling and filling the smallest gaps](backfill.md) added 13 and 30 qualifying games respectively. The two selections overlap. Popularity sampling found more new combinations of games and topics, 65 against 56. The better policy depends on the question a maker needs to answer.

The [next pass](depth-round.md) allocated more reading to games further from the threshold. Across both updates, an assistant reviewed 1,061 proposed additions against their source passages and kept 737. This added 287 game and topic combinations at an estimated CNY 22.18. The updates deepen 133 sampled titles with some overlap between passes. The qualifying count across all groups rose from 245 to 336. The number of titles with at least one player account stayed at 4,099.

The combined edition contains **16,224 searchable records**, including **14,053 player accounts**. Of 13,848 Steam reviews, 9,095 were in English and 4,753 in Simplified Chinese. The other 205 accounts came from public discussions. A total of 5,241 player accounts were published between January 1, 2026 and the collection cutoff. A recent account can refer to an earlier game build.

### What a maker can find

One anonymous question asked about two shop display errors. The first search result said rerolls felt expensive. The second reported incorrect reroll prices and owned item counts in *Coffee Caravan*. A maker can test both displays against the underlying values before and after each reroll. Only the second account motivates both checks.

In a [masked assessment](depth-search.md), a directly relevant statement appeared among the first three results for 24 of 25 questions with the updates, up from zero. We wrote these questions from the additions. They measure access to the new material and favor the updated collection. On 36 older questions the same 33 target records remained in the first five. A subsequent [MCP client check](../../eval/v04/depth-round/mcp.json) found 24 of the 25 new targets in the first three with the default mode and 23 with semantic search. Both missed an unnamed game about meeting increasingly difficult goals with a fixed number of plays.

### Can the writer use what the search finds?

We [repeated the questions](depth-answers.md) through two fresh MCP sessions, alternating which edition answered first. Both received the question and a review filter. The game ID, target record and expected answer were withheld. Each question started a new conversation. A separate assistant read the anonymized pairs, cited statements and limits. A pass required a direct and complete answer, support for every factual detail and successful inspection of its citations.

| New material | Questions | Target cited after updates | Full pass in study edition | Full pass after updates |
| --- | ---: | ---: | ---: | ---: |
| Game named | 15 | 15 | 0 | 14 |
| Game unnamed | 10 | 9 | 0 | 9 |
| **Total** | **25** | **24** | **0** | **23** |

The study edition supplied six partial answers. In the updated edition, the missing *Word Play* record accounted for one failure. The other was a consequential inference. A *Gas Station Simulator* player described crashes without automatic saving. The answer said progress was lost. It could be correct, but the citation never confirmed the loss. We would test whether progress is recoverable after a crash.

The 50 consultations and 44 inspections used 126 hosted completions at an estimated CNY 0.28 at peak rates. The result establishes that these particular additions reached the final answers. It cannot estimate accuracy across the collection or the quality of a design change.

### What if the maker asks first?

An independent AI wrote [20 questions and grading criteria](../../research/maker_questions/briefs.tsv) without seeing the library. A maker might ask how unlimited undo affected a player's willingness to experiment. Each question requested an actual player experience without naming a game. Both editions received the same question and genre, with Steam reviews and public discussions enabled. We withheld the criteria. One AI assessed the answers in shuffled pairs. Another rated the candidate records without seeing the answers.

| Result on the same 20 requests | Original collection | With 737 additions |
| --- | ---: | ---: |
| Returned a verifiable citation | 20 | 20 |
| Answer fully supported the requested interaction | 1 | 1 |
| Answer provided a supported partial example | 12 | 12 |
| Reviewer could not verify every claim from the visible citation text | 2 | 4 |

The last row measures the match to a particular display. The reviewer could not see every field available to the writer. Two flags concern a catalog genre tag and a positive stance label. Both were present in the structured records. Neither filled the missing condition. The [complete results](../../research/maker_questions/README.md) include the reader disagreements, metering, limitations and reproducible calls.

In the undo example, the writer cited unlimited movement. Returning to archived reviews produced four additional observations after independent checks. One player in *Qbik* specifically linked unlimited undo to trying different ideas. In [three paired repeats of the writer](../../research/maker_questions/followup/writer.jsonl), keeping the prompt and search terms fixed, the original evidence led to the movement example three times. With the added observations, the writer picked *Qbik* three times. These four observations remain outside both tested editions.

An [exploratory passage search](../../research/maker_questions/prospect.md) then compared the original requests with model-expanded terms. The two routes surfaced direct matches for two and three questions respectively. Their union covered four, with a larger review budget. All six direct excerpts came from five previously sampled reviews. In every case the earlier process had selected a different, nonoverlapping passage. This is a reason to preserve access to other parts of a review when a maker asks a new question.

### Original sources

We sample [Steam reviews](https://partner.steamgames.com/doc/webapi/IUserReviewsService) in English and Simplified Chinese, [Steam announcements](https://partner.steamgames.com/doc/webapi/ISteamNews), [public discussions](community.md) and [Wikipedia gameplay sections](wiki.md). The 481 retained article adaptations cover 206 games. The article revision date cannot identify the game's software version. Each rule credits its source and links to the [reuse notice](wiki-notice.md).

The [collection pipeline](collection.md) sampled 545,678 distinct Steam reviews, 100,022 news records and 2,740 discussion posts. It extracted 136,708 candidate windows. After screening, **14,056 new notes** remained. Adding the Simplified Chinese sample contributed 564 games without an English review in the retained set. Forum discussions contributed another 17 without a retained Steam review. These comparisons use this run alone.

The public archive contains paraphrases, structured observations, byte ranges, digests and source locators. It omits raw player text and account identifiers. Coverage depends on language, sampling limits, available sources and filtering. A high note count is a poor proxy for popularity or enjoyment.

## A vote can hide a complaint

One Catan Universe player recommended the game and described a ten-second wait to roll while the turn clock ran down. Filtering to negative reviews would have missed the complaint. Transferring the full game's positive vote to the timer would have reversed its meaning.

Each observation distinguishes the interaction, its conditions, the response and the writer's appraisal of that interaction. When separate readings disagree about the appraisal, the stance remains unassessed. A maker can still investigate the timer. The complaint cannot tell us how much time a different game should grant.

In the new Steam sample, 6,114 negative reactions to a specific interaction had a known overall recommendation. **2,257 of those criticisms came from reviews recommending the game**. Filtering those reviews out would remove every such criticism for 649 titles. A further 18 locally negative reactions lacked a recorded vote. These are selected examples and model interpretations. They cannot estimate the share of all players who disliked a feature.

### From a passage to a note

A deterministic sampler selects passages and records their source locations. DeepSeek Flash proposes English statements and structured fields. Later calls check alignment, challenge the statement against the passage and verify attached fields. Two admission checks test factual support, scope, usefulness and labels. A final check considers a single survivor at a time.

Request and response digests connect these stages. [Trace two candidates](collection.md#start-with-one-record) offline. The second passed both admission checks. An assessor reading the original passage found that a predicted bounce had become a reported collision. The candidate was withheld.

### Measuring the error

An independent coding assistant read the original passages before seeing proposed annotations. These evaluations have no human labels. In calibration, 86 of 120 proposals passed every criterion. The [selected screen](quality.md) kept 84, of which 66 passed. It lost 20 acceptable examples and let 18 defects through. These trade-offs are important when a designer needs a rare example.

The [fresh assessment](precision-audits.md) covered 180 records. All 180 passages resolved, 159 statements were faithful, 143 were also useful and **132 passed all fields**. The 48 failures remain in the evaluation and were excluded from retrieval. The equal quotas per group differ from the collection mix. The assessment cannot establish a corpus-wide accuracy rate.

Source resolution and faithful interpretation are separate checks. The distinction draws on [FActScore](https://aclanthology.org/2023.emnlp-main.741/) and [RARR](https://aclanthology.org/2023.acl-long.910/). FunAtlas also asks whether a game maker could identify an action, a constraint and something observable to test.

We also [repeated each model check twice](repeatability-plan.md) with identical inputs. Precision stayed between 78.6% and 79.3%, yet 25 of 120 observations changed admission status across the three rounds. Even unanimous approval left 14 errors in 72 observations. The [recorded decisions](../../eval/v04/field/repeatability.json) explain why an agent should be able to inspect a source and challenge an interpretation.

### How a two-character number became one

In the combined edition, 594 accounts from 481 games have separate condition and response fields. Can a maker use two short phrases in place of the complete account? In a [separate experiment](quality.md#does-a-second-reading-help), 87 previously assessed statements produced 72 pairs of conditions and responses. An assistant judged 45 usable in isolation. A second model check withheld 12 errors and seven useful pairs. Fifteen defects survived.

The copying model correctly returned a production rate of **5%**. Our experimental parser stripped the percent sign. The next model approved **5**. We kept the original scores, left these experimental phrases out of the edition and added a numerical boundary check to the release audit. The interface treats these fields as search cues and shows the complete statement.

## How a question travels

A designer asks whether to warn players before they reroll a shop. A follow-up says the prices were already visible and the player wanted to protect a reserve. Repeating the advice to display prices would ignore a useful correction. The second question concerns whether the cost of losing the current offer was clear.

1. **Understand the request.** The planner distinguishes a design question, a request for sources and a calculation about stated rules. It can retain selected designer statements, reopen a citation and request searches from different angles.
2. **Find comparisons.** PostgreSQL full-text matching and pgvector cosine search retrieve candidates after scope checks. A multilingual E5 encoder supplies vectors. DeepSeek Flash handles language understanding and advice. The maker can restrict a title, genre or source channel.
3. **Inspect evidence.** A result has a key, date, source role, statement and limit. The service binds citations to stored records. For new field additions, inspection exposes disagreements, extra assessments and the last review request digest.
4. **Propose a test.** A proposal identifies a mechanism, another possible explanation, a change, a measurement and an observation that would weaken the advice. A maker can ask what changed after a correction or decline the suggestion.
5. **Measure behavior.** With explicit access to a build, a separate browser service can try controls, replay the sequence and look for an alternative path.

The [example client](agent.md) starts a private stdio session. Search and inspection run without a model key. A live consultation sends the chosen game context and selected evidence to the hosted provider. Local tools can count legal hands and payment orders when the maker supplies an explicit rule model. Those assumptions are visible to the caller.

See the [dialogue design](engine.md) and [retrieval protocol](../../eval/v04/dialogue/protocol.md) for the scope rules and evaluation populations.

### Which sources survive the conversation?

A [candidate search planner](reference.md) put one more target in the top five on 72 development questions, moving from 63 to 64. On 36 new questions it dropped from 32 to 30. The original planner remains the default.

We then allowed a [second search](source-check.md) on an insufficient factual answer. For one identified game the search can reconsider an inferred source type. Any explicit restriction from the caller still holds. Within the later run, the first writer saw 32 of 36 target records and cited 31. After the extra search, the selected evidence contained 34 and the answers cited 33. Two gains came from developer announcements that the original search had missed.

In 18 related questions that asked for an unsupported inference, none of the answers asserted that inference. Four answers still made a smaller factual mistake. One split a single player's comments across two speakers. A [stricter writer](limits.md) raised the number passing all narrower checks from 14 to 17 but lost a designated citation on a different set of questions. It missed its adoption criterion.

## A convincing answer can still break a rule

An online game must advance exactly 30 seconds after a turn starts. A five-second dice animation locks all input. A recommendation to pause the match clock for the animation would move the deadline to 35 seconds. The designer rejects that option.

In a [development conversation](../../eval/v04/dialogue/constraints/checked/example.json), the revised proposal kept the deadline and compared two ways of displaying the lock. The headline correctly allowed 25 seconds of input in both versions. **The rival prediction still said the player lost 25 seconds.** The actual loss was five seconds. This response fails a full arithmetic check.

### What the second pass buys

For eligible follow-ups, a separate call checks a draft against the designer's fixed conditions. It can reject it and allow one repair. If a revised answer fails again, the service withholds the proposal and asks for clarification. The checker and writer share a model and can share a mistake.

The [paired writer study](constraints.md) supplied a fixed brief, previous suggestion and correction to both arms. Source retrieval was disabled in this test. The final procedure was frozen before writing the fresh cases. An assistant graded masked replies.

| Criterion on 12 fresh cases | Original | With revision and check |
| --- | --- | --- |
| Feasible under the rules | 8 | 9 |
| Explicit resource check | 10 | 10 |
| Addresses the correction | 11 | 11 |
| Usable experiment | 11 | 10 |
| Provider requests | 12 | 28 |

Three infeasible proposals became feasible and two moved the other way. The extra requests bought a small net gain in feasibility on this set. They also produced one fewer usable test. The earlier prompt-only comparison used different cases and cannot serve as its baseline.

A maker should read both predictions and verify executable claims against the build. An accepted answer is a proposal to investigate.

### Do examples help a designer follow the rules?

In a [separate first-turn experiment](../../eval/v04/first-turn/results.md), a complete pass required one feasible change, competing explanations of the same voluntary decision and a measure that could reverse the recommendation. Each writer saw the same brief with or without the retrieved records. Two assistants independently reviewed masked answers. These results concern one recommendation per case. They cannot predict an entire game-making session.

| Out of 24 briefs | With records | Without records |
| --- | ---: | ---: |
| Legal under the rules, both assessors | 11 | 17 |
| Compared the decision, primary assessor | 21 | 17 |
| All criteria, primary assessor | 9 | 12 |
| All criteria, second assessor | 9 | 11 |

Examples helped the writer contrast possible explanations while it overlooked constraints more often. A proposed first-turn audit caught none of the failures identified by either assessor. A [more deliberate writer](../../eval/v04/deliberate/results.md) ran out of output tokens on 21 of 48 attempts. On [12 independently prepared cases](../../eval/v04/validation-writer/results.md) it left 11 of 24 opportunities unanswered. We kept it out of the service.

A [follow-up comparison](followups.md) separated fixed rules from rules a maker wanted to change. A candidate answered more editable cases successfully, three of eight against one. Feasible proposals on fixed rules fell from eight of twelve to seven. The service keeps the original writer and carries the last maker brief across design turns within a session.

The [session check](../../eval/v04/reference/serving.jsonl) returned responses on all 14 turns in two fresh MCP sessions. It took 35 model calls. It missed a target account on one of four retrieval probes and proposed revising a hint when a maker asked about changing a fuel rule. Transport success, relevant retrieval and useful advice are three different outcomes.

## What a correction can change

A player's comment about another game and an observation from the current build answer different questions. The maker can attach a measured replay to an analogy while preserving the original source.

| Scope | What changes | Who controls it |
| --- | --- | --- |
| Conversation | A constraint, correction or reopened citation changes the next question. | The caller in one session. |
| Project | A reviewed attachment or exclusion affects later sessions in that project and edition. | An operator with local access. |
| Collection | A new approved observation changes the available evidence in a new edition. | The dataset operator. |

### A challenge needs a boundary

The client can nominate feedback. A pending note cannot change a response. An operator can attach it, exclude a source for this project or withdraw a decision. Sharing the attachment with the hosted writer is a separate permission. A normal A/B vote never enters this queue.

The [feedback study](feedback.md) uses the cat game to make the distinction testable. It checks what reached the writer before approval, after sharing the last move, after adding a winning alternative and after withdrawal. It separately checks the permissions of a second project. A changed model input establishes that the evidence arrived. Whether the reply used it well requires reading the reply.

### Updating the public evidence

A [bounded refresh](updates.md) advances Steam review and announcement cutoffs independently. Approved changes identify their parent edition. A process can select the new version or return to the earlier one. The original publication time determines which period a player account belongs to. Collection time alone cannot make an old review recent.

## Testing the game maker

Sky Post is a short delivery game. Each round has five flights and one free card choice. Two comparisons give the design service different opportunities to help.

| Comparison | Shared inputs | What may vary |
| --- | --- | --- |
| New design | Brief, artwork, interface, budget and revision request. | Rules created by each maker and its later edits. |
| Shared draft | The same playable rules and all shared inputs. | Each maker's diagnosis and proposed revision. |

One maker in each comparison can use FunAtlas and receives a separate trial report. Both can inspect their own build. The makers run in isolated sessions. The design service cannot write to the game. A reviewer receives access to one exported runtime.

The research question is whether evidence and observed play lead to a more defensible revision. The practical question is which game people prefer. The first can be investigated by tracing a call, an objection and an edit. The second needs people.

### When either free card can be right

Start the [shared draft](../../eval/v04/trials/starter.js) in weather 733. Play Glide and Sprint, then pick a free card. The last three flights determine which card is useful. The destination is 22 km away.

| Plan for the last three flights | Pick Tailwind | Pick Storm Run |
| --- | ---: | ---: |
| Glide, Glide, free card | 19 km | 22 km |
| Sprint, free card, Glide | 22 km | 18 km |

Tailwind strengthens the next Glide. Storm Run needs three fuel to travel seven kilometers. An agent can [enumerate those plans](draft-choice.md) across nine openings. In this draft, 23 of 243 matched plans deliver only with Tailwind and 20 only with Storm Run. Five openings allow both directions. The counts show exactly when the choice matters. They cannot tell us whether players notice the trade-off.

### Did the makers change anything consequential?

In one [draft playtest](trials/results.md), a pilot played Glide twice and kept Tailwind. The ship finished one kilometer short with five fuel left. After that opening, Tailwind allowed zero winning continuations out of 27. Storm Run allowed seven. All the buttons worked.

The reviewer proposed exposing those counts. The maker worried that this would give away the answer and asked whether to turn saved fuel into distance instead. The service's reply referred to a mandatory fuel event that did not exist. Both makers ultimately made that losing sequence winnable. Only one had seen the report.

For each weather we held all six button positions fixed across the two final games. There are 486 possible sequences. In New designs a button can play a different card on either side. Shared draft fixes the cards and their positions.

| Pair and weather | Both deliver | With FunAtlas only | Independent only | Neither |
| --- | ---: | ---: | ---: | ---: |
| New designs, 733 | 107 | 91 | 129 | 159 |
| New designs, 1991 | 85 | 102 | 94 | 205 |
| Shared draft, 733 | 77 | 57 | 36 | 316 |
| Shared draft, 1991 | 84 | 57 | 34 | 311 |

These counts show how often the two games differ under a specified replay. People choose actions after seeing the current state. Neither a higher delivery count nor an automated pilot win establishes that a design is more enjoyable.

### What counts as a result

A valid path to a win establishes reachability. A successful replay establishes that the tested controls reproduced the reported states. A browser test cannot show that a person understood a card, enjoyed a decision or would choose to play again.

The [trial protocol](trials.md) keeps the prompts, art references, maker summaries, tool arguments and responses available for review after a choice. The intervention combines consultation, retrieval and a played report. Each comparison has one generated pair. Generation variability and exposure order remain plausible explanations for a preference.

## Operating and reproducing the system

A maker needs an answer soon enough to use it. In a six-trial [database pilot](performance.md), an upgrade from a smaller evidence edition left PostgreSQL using a slow query plan. The second request still took a median 2,342 ms. Refreshing table statistics brought the median to 182 ms. All 18 responses had the same digest. The installer now updates statistics after writing a new edition.

Repeated source filters exposed a different failure. The eleventh call on one connection timed out under automatic planning. With custom planning in each read transaction all 40 calls completed. In the [client benchmark](latency.json) the expanded MCP server started in a median 6.76 seconds. Semantic search then took a median 103 ms. Inspections took 5.8 ms. These timings exclude hosted model calls.

### Cost accounting

The [meter](costs.md) separates cached input, uncached input, generated tokens and incomplete replies. Local reservations use a conservative peak-price ceiling. Estimated cost uses the request start time and recorded tokens. Replaying a cached request can recover the exact response without a new charge. A new provider call can produce a different answer.

The [field receipts](../../eval/v04/field/audit.json) reconcile **162,060 distinct requests** to an estimated CNY 367.43. Checking statements against passages accounted for CNY 204.63. Of this, CNY 11.00 went to smaller retry groups. They supplied 394 retained observations, including the only new field observations for 72 games. The scope excludes separate experiments, listing screening, article processing, gameplay and other clients. It cannot reconstruct the provider invoice.

The broader [development window](costs.md#a-development-window) recorded an estimated CNY 402.15 for 182,685 returns, including approximately CNY 29.41 for incomplete generations. The field study and the historical additions overlap that total.

### Reproduction levels

| Goal | Starting point |
| --- | --- |
| Inspect one source decision | Run the two examples in the [data guide](data.md) after extracting the archive. |
| Repeat the data audit | Run `make studio-field` in the source tree. |
| Check the code and studies | Run `make test`. Use `make verify` for database and encoder tests. |
| Try the maker workflow | Follow the [agent guide](agent.md). The default example uses local search. |
| Run a new game study | Follow the [playtest permissions](playtest.md) and [trial protocol](trials.md). |

Replaying archived answers checks consistency. Recollecting public sources or generating new games tests a different population. Consult the [release guide](release.md) for the package contents, exact dataset identifiers and publication limits.

### What would justify a claim about player preference?

A future test would need several independently generated pairs across different briefs. Give the two makers within a pair the same starter files, artwork, time and model. Log usage and retain failed attempts. Check both games for control and replay errors before recruiting participants. Publish the rule for handling pairs that fail these checks.

Randomize which build people see first. Hide the production histories until they commit a preference. Offer a tie and record confusion separately from enjoyment. Analyze preferences by game pair as well as by player. Many votes on one pair can tell us about those two games while saying little about other briefs.

The current intervention combines design consultation and a played report. Separating their contributions would require additional conditions with each offered alone. The present results support a narrower conclusion. A game maker can trace a suggestion from a player account to a design debate, then use a playable build to challenge it.
