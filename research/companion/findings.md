# What does a general model gain from a game reference library?

**19 December 2026 · Frozen data from 15 December · DeepSeek Flash · No web in any model arm**

A maker can ask “Can a hint give away too much?” from memory. A narrower question is “What actually happened to a player who made a mistake near the end of this puzzle?” These tests measure different parts of that conversation.

One example from the later player study illustrates the distinction. Given *Colorful Recolor*, undo, and a wrong input that required restarting a long puzzle, the unaided answer said the player used undo. With the matching document withheld it said the same thing. The published paraphrase reports that the **absence** of undo was a serious problem for that player. The first design question changes from whether someone used a feature to how costly one bad input can be. A single account cannot tell us how many other players agreed.

To inspect the case, open **Player accounts** in the [offline reader](validation.md#recompute-the-comparisons) and search for `puzzle-13`. The 12 July 2026 account is `g2052680-r0c779edc08496d-58ff557d36`. Its locator covers bytes 947 through 1237 in the archived review field. A public Steam search may return different results. The [public export](quality.md#reproduction) includes a digest and paraphrase. It cannot recover the private original.

[Original plan](plan.md) · [Scoring rules](scoring.md) · [Primary results](results.json) · [Replay](validation.md) · [Data limitations](quality.md)

## Which claim survives the comparisons?

| Measurement | Model alone | Model with plain BM25 | Model with FunAtlas text search | Matching document withheld |
| --- | ---: | ---: | ---: | ---: |
| Recover a masked value in a dated developer note | 24/120 | 120/120 | 120/120 | 26/120 |
| Recover one recorded player's response to a condition | 16/120 | 120/120 | 120/120 | 8/120 |

The first row was a primary test. The second was a follow-up. Supplying matching text helped a model recover a particular record. The simple index achieved the same scores. Both tests gave the title and cues from the target and selected cases where the requested information was known to exist. They cannot tell us how often a useful precedent exists for a new game, how faithfully every original was paraphrased, or whether a different assistant with web search would find it. The comparisons below examine broader requests.

## A. Recover one number

The 120 different titles span six catalog groups, 20 per group. For example, one 25 July 2022 change to *Draft of Darkness* reduced the Mind Palace energy cost of Dark Cannon from 3 to 0. We hid the second value. The same title, date, incomplete English note and output schema went to every arm. We removed the entire matching document and rebuilt the index in the withdrawal condition. A model could answer without knowing an internal ID.

- Unaided, the model got 24 right, 34 wrong and returned 62 unknowns. Three wrong answers had self-reported high confidence. After withdrawal, 26 were right, 25 wrong and 69 unknown. Three wrong answers again had high confidence.
- In both search arms all 120 target records were exposed. Relative to no sources, 96 became correct and none became wrong. The paired difference was +80.0 percentage points, 95% title bootstrap interval +72.5 to +86.7. The adjusted sign-test p was below .001. Only the cued lookup passed the original primary decision rule.
- In 101 cases, the named game had at most four eligible developer records. In 56 there was one. The two systems returned the same ordered keys on 119 questions. Almost all the work came from title, role and the information in the document.

## B. Recommend a change to a new design

The brief author saw a game group and situation without the library. A batch returned six questions instead of five. All five assigned slots in that batch stayed unresolved. The 115 other briefs produced 345 valid proposals. The writer received the same task, constraints, output schema, temperature and token limit. Only the possible reference block changed. It could ignore every source. In each search arm it marked at least one reference as used on 11 of 115 briefs. The two retrieval methods shared the same ordered keys on only three briefs.

| Comparison, first system as candidate | Wins | Losses | Unresolved | Net per 120 | 95% batch interval | Adjusted p |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Companion vs unaided | 37 | 21 | 62 | +13.3 pp | 0.0 to +26.7 | .526 |
| Companion vs plain BM25 | 32 | 34 | 54 | −1.7 pp | −13.3 to +10.0 | .648 |
| Plain BM25 vs unaided, descriptive | 39 | 21 | 60 | +15.0 pp | +1.7 to +28.3 | — |

Here pp denotes percentage points. For the first comparison, unresolved means 56 order disagreements, five missing briefs and one incomplete comparison. For the second it means 46 disagreements, five missing briefs and three ties. Across all pairs, the first displayed proposal won 464 of 685 valid judgments, the second 203, with 18 ties. This is strong evidence of presentation bias. Reversing the order and requiring agreement retained losses as well as wins. The same judge family still produced both votes. Five interrupted judgments are [accounted for separately](interrupted.json). None was replaced.

On the first comparison, both orders flagged a rule issue on two companion answers and four unaided answers. In the direct comparison with plain retrieval the counts were zero and four. These are pair-dependent flags. Neither primary design comparison met the planned threshold. A claim of a reliable improvement in design advice would go beyond this test.

## C. Use it while making a game

The [Honey Hop experiment](maker/README.md) has spoilers. Two isolated agents implemented and revised the same three-choice game task with identical starting instructions and art. One made 15 successful local FunAtlas calls and disputed a weak analogy. Both games have seven winning sequences out of 27. The [browser report](playtest.md) distinguishes a sampled failure, a proven recovery and an untested branch. Neither outcome count nor tool use tells us which game people prefer.

## When a specific player's experience matters

[Follow-up plan](conditional-plan.md) · [Individual outcomes](player-results.json) · [Masked reading](reading.md)

We drew 120 different titles outside A. The question gave a game, a mechanic and a condition from one player account. It did not supply the recorded reaction. These cases come from the 608 notes with both annotations. A cue can make a particular outcome likely. Two same-family graders checked each distinct candidate against its specific source. Other reactions could be perfectly plausible in a different session.

The unaided model offered 82 answers and 38 unknowns. It matched the expected response in 16. When the target document was withheld, 71 answers and 49 unknowns yielded eight matches. Both retrieval systems exposed all 120 target statements and produced the same ordered lists. In 81 questions, four slots could hold the entire eligible pool. In the 39 larger pools the counts were 5, 39, 39 and 0 in the order shown in the first table.

All 120 passes in each retrieval arm reflect the two rubrics. Exact matches after case and punctuation normalization were one with plain BM25 and zero with the companion. A [secondary reading](reading.json) of 53 candidates included all five disagreements. Among 25 automatic accepts the reader marked 23 as faithful and two as partial. One answer left the target of a bomb ambiguous. Another omitted a one-turn limit. Among 23 automatic rejections, 22 were judged wrong and one partial. The five disagreements received three negative and two partial readings. This single AI reader knew the totals. The sample overrepresents disagreements. It cannot establish a human error rate.

Three examples selected **after** scoring show why a general design principle and a report of an event can lead to different next questions.

| Case | Unaided answer, summarized | What the selected record says | A maker could investigate |
| --- | --- | --- | --- |
| Colorful Recolor · puzzle-13 | The player used undo. | The player objected to the absence of undo after a wrong input forced a long restart. | How many actions must a player repeat after a single mistake? |
| Incremental Town RPG · idle-03 | Repeatedly defeating the dragon unlocked the world map. | The player could not tell whether the map was empty or how to unlock more. | Can a returning player identify what changed? |
| Throne of Bone · deckbuilder-11 | All classes had been unlocked and variety felt insufficient. | After almost 15 hours a player kept returning to explore builds and class unlocks. | Does another unlock create a reason to play a different build? |

The question in the final column is editorial. The player did not run that test. Resolve these examples with `inspect_evidence` and the keys `g2052680-r0c779edc08496d-58ff557d36`, `g2895430-r224e479d7e7a43-4c6eb82d36` and `g1866630-rf869dac4288073-76cc3463d8`, respectively. The [compressed archive](players.json.gz) retains the questions and answers.

### What changed when we removed a document?

[This diagnostic](withdrawal.json) is a post hoc partition of the same assignments. No calls or grades were added. An empty result after removal gave the writer exactly the same request as the unaided arm in 81 number questions and 61 player questions. This includes the *Colorful Recolor* example. Different calls can produce different answers to identical requests. The replies matched byte for byte on 75 of those 81 and 37 of those 61.

| Questions retaining other notes | Model alone | With the target, plain search | With the target, companion | Without the target |
| --- | ---: | ---: | ---: | ---: |
| Masked number | 6/39 | 39/39 | 39/39 | 5/39 |
| Recorded reaction | 7/59 | 59/59 | 59/59 | 2/59 |

The number of notes often fell as well. With **four notes on both sides**, scores dropped from 2/2 to 0/2 and from 10/10 to 0/10 after removal. Nine of the ten reaction examples came from deckbuilders. Equal note counts still permit different word counts and relevance. These are small, selected subsets. They help explain the aggregate result but cannot isolate a general effect of replacing one source.

For plain search and the companion, the entire provider request matched on 119 of the 120 number questions and all 120 player questions. These lookups test access to the requested information. They offer very little evidence about which ranking method to choose.

## Can a maker find a precedent without naming a game?

[Plan](examples-plan.md) · [Outcomes](examples-results.json) · [Diagnostic plan](recheck-plan.md) · [Recheck](recheck-results.json)

There were 120 fresh assignments. An arcade batch returned six questions, leaving five slots unresolved and 115 valid briefs. The unaided writer could recall any game. It returned 112 examples with 48 distinct title strings. It named *Slay the Spire* 32 times. Two rubric variants agreed on a direct textual fit in **36 of 120** slots. They took the stated premise as given. The game facts in those answers were never independently verified. A result can sound precise and still be wrong.

Each search system supplied up to eight notes. A reader could choose one or abstain. We graded the first result and the chosen one. A direct match needed the same consequential action and a corresponding condition, failure or consequence. The graders saw one statement at a time without the game field, the retrieval method or the other examples. Style can still expose origin.

| One candidate per assignment | Direct in both readings | Adjacent in both | Both said unrelated | Disagreement | Missing or declined |
| --- | ---: | ---: | ---: | ---: | ---: |
| Memory, written for the question | 36 | 44 | 3 | 29 | 8 |
| First BM25 result on original question | 0 | 6 | 75 | 34 | 5 |
| Reader on BM25 results | 0 | 15 | 29 | 57 | 19 |
| Reader on companion results | 0 | 13 | 24 | 59 | 24 |
| Reader on companion with all action terms, diagnostic | 0 | 13 | 20 | 71 | 16 |
| Reader on companion with all terms and E5, diagnostic | 0 | 18 | 24 | 67 | 11 |
| Reader across genres with three descriptions, diagnostic | 0 | 32 | 11 | 71 | 6 |

The initial experiment required two to eight action terms. A script rejected 63 well-formed responses of nine to fifteen words. That was a defect in the experiment. The product accepts a query up to 1,200 characters. Only 52 lists could enter the original action-term comparison, where the companion reader chose 45 examples. Its primary textual-fit contrast with memory was −30 percentage points, 95% batch interval −40.8 to −20.0. The other three contrasts were tied at zero. The [original results](examples-results.json) preserve all misses.

We then passed all 115 original term strings unchanged. We added E5, then searched across genres using the brief, terms and optional memory example as a search hint. Neither reinstating the lost strings nor widening retrieval produced a direct raw-note match. The last condition found more partial analogies and many disagreements. It also changed the search space and inputs. We cannot credit a single ranking component for that change.

One maker's prototype locked an elemental stance at the start of a run. A player note described getting stuck with early talents when a mid-run item suggested another build. The new item and a bad enemy matchup are different pressures. Both can motivate a test of whether an irreversible commitment is legible when made. The raw account cannot explain that transfer on its own.

**This test paired tailored writing with short recorded observations.** It is evidence against handing an agent one raw search result as a finished precedent. It cannot show that the model's recalled game actually works as described or that the archive has no relevant observations. The following experiment asks both arms to explain a comparison.

## Can a writer turn a partial analogy into a useful comparison?

[Follow-up plan](comparison-plan.md) · [Preserved outcomes](comparison-results.json) · [Parser audit](sensitivity.json)

On a fresh set of 120 artificial briefs, we let the same model write a comparison on each side. One side could recall a title and write a premise. The other had to select one of up to eight screened notes. Both had to describe a shared decision, a limiting difference, a local test and a result that would reverse the proposal. The application supplied the selected statement verbatim. Memory had two extra fields to write and much greater freedom to choose the example.

**The nominal advantage is unreliable.** Both graders accepted 95 comparisons with references and 63 from memory under the frozen parser. The nominal paired effect was +26.7 points with a batch interval of +14.1 to +40.0 and p = .00131. But the parser rejected 55 memory answers and 11 reference answers before judging them. One redundant response-format field explains all 55 on one side and ten on the other. Of the 109 graded library answers, 66 still contained a reference label in the prose. Although IDs were dropped from structured fields, graders could sometimes infer the condition.

| Check | Model alone | With references |
| --- | ---: | ---: |
| Originally graded | 65/120 | 109/120 |
| Readable after removing only the redundant format tag | 120/120 | 119/120 |
| Useful in the 61 pairs with both grades | 59/61 | 52/61 |
| Passed both reference support checks | Unverified | 80/120 |
| Useful and passed both reference support checks | Unverified | 76/120 |

The completed pairs are a selected subset. Forty of those 61 library comparisons passed both usefulness and support. Across all 120 assignments, 24 support judgments disagreed. The support checks ask whether the proposed parallel follows from the cited paraphrase. They cannot authenticate a claim about a real player.

Parsing now accepts the exact redundant tag and still rejects a response with an unexpected assertion field. We retained the original outcomes. If the 65 newly readable replies have any possible set of passing grades, the difference in passing counts can range from **−23 to +42**. That is a sensitivity bound, independent of sampling uncertainty. We made no new model requests and granted no retrospective credit. A new comparison should apply a common format before assigning blind rubrics, flag identifying strings in free text and independently check the historical claims in both arms.

## Why store the records?

Keep a dated fact or individual reaction if a reader could check it and its absence could change the question. A general model can propose a hint, suggest more feedback, or name a famous example. The library gives a maker a particular account to inspect, a conflicting account where one is known, and a stable way to withdraw a premise that fails review. A scoped lookup already works well with plain search. The case for maintaining the library rests on those inspectable records and revisions. The studies give no basis for promising better ideas on every brief.

One [real maker exchange](maker/README.md) shows how to use a weak match. The maker looked up a report about insufficient enemy previews, then disputed its relevance to a three-choice game with an immediate restart. The service set the note aside, searched again and kept the objection in that project. That sequence is useful to audit even when the maker ultimately keeps its own plan.

A separate [update example](engine.md) shows how the engine treats saved decisions and browser observations. A directly observed meter mismatch can be reproduced on a particular build. Inferring that a person was bored would need other evidence. Recorded changes and private playtests never become evidence of enjoyment by themselves.

## Reuse and cost

Run the [archived case reader](validation.md) to inspect every assignment from the two lookup tests, the primary design comparison and the written analogy study. These are four sets of 120 slots with different endpoints. The reader includes adverse results, the original replies, order-specific decisions, record IDs and source locations. The earlier untitled search diagnostics have separate records linked above.

The [usage reconstruction](costs.json) counts 5,789 complete provider replies in this round. The 2,131,676 input tokens include 271,964 cache hits. There were 199,957 output tokens. The repository's peak-rate estimate is CNY 5.32995856, plus CNY 0.018914 in two unresolved reservations. Three additional interrupted slots have no reservation. The total estimate including reservations is **CNY 5.34887256**. It excludes previous collection, CLI usage and infrastructure. The provider invoice may differ. All scores are specific to this model deployment, date, static English paraphrases and set of tasks.
