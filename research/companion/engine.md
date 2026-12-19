# A reference service for a game maker

A maker can ask for a reference, inspect both sides of a conflicting account, dispute the transfer and save a reversible change to a private brief. The same local service can run without a model key. The client then writes the recommendation. The optional external writer requires two choices, the operator's `--hosted` flag and the caller's `send_to_flash=true`. Its output is labeled as a draft. The tool returns the original sources separately, even if the writer uses none.

## Search and reading

[Karpathy's LLM Wiki](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f) suggests retaining links and checking the knowledge base for gaps and contradictions. FunAtlas keeps the source notes immutable, compiles checked links and editorial design questions, then rebuilds each reading list against the visible edition. No user assertion automatically changes a shared article. The [quality audit](quality.md) spells out missing fields and document checks. The ordering of the reading list is editorial. It prioritizes contrasting accounts and explicit context. It cannot measure how common a reaction is.

The baseline uses SQLite FTS5 BM25 on the English statements. Title, game group, source role and topic constrain admission before filling any result slots. Search words are literal tokens. Title matches, editorial text and private project claims do not supply words in that index. The text companion preserves the top literal match. It also searches up to four clauses, combines candidate ranks by reciprocal rank fusion with constant 60, and can display one checked companion record alongside a selected note. It collapses duplicate documents and repeated statements. A user can see the matched terms, neighboring link and reason for inclusion. A search hit does not assert that a question has been answered. The optional E5 index adds a multilingual retrieval lane, with no generative role.

## How much did that help on known pairs?

[Protocol](recall-plan.md) · [Per-query results](recall.json). There are 115 distinct first notes on 175 checked pairs. Each query uses a first statement with its document blocked. Any paired player record in the first four counts as a hit. All cases are development material. No hidden maker brief was used.

| Player note search | Across all titles | Within the named title | Within the title, more than four eligible | Median time, all titles |
| --- | ---: | ---: | ---: | ---: |
| Plain BM25 | 12/115 | 93/115 | 69/89 | 52 ms |
| Text companion | 13/115 | 92/115 | 68/89 | 54 ms |
| Companion with E5 | 14/115 | 95/115 | 69/89 | 97 ms |

The title restriction supplies real information. It is useful only when the maker has an example in mind. On the 89 larger pools, adding E5 to the companion recovered as many paired records as plain BM25. These data give little reason to require E5. The optional E5 index took 305 seconds of wall time and about 29 MiB on this host. Across unrelated games, an unjudged result can still be a useful analogy. These counts cannot establish that retrieval improved a design.

## What gets updated?

[STALE](https://arxiv.org/abs/2605.06527) studies how later evidence can invalidate an earlier memory. Here the system tracks explicit dependencies. It makes no claim to understand every implicit contradiction. Changing the brief, build, edition or browser report retires old proposals. A source review retires proposals using that source even after withdrawal. Switching away and back creates a new project epoch. Reviewed source exclusions apply to subsequent calls. A proposal stores its test and the result that would warrant reconsideration.

- During a conversation, a disputed note becomes unavailable in that session and the same search runs again locally. A short follow-up can reuse the last search only in an unchanged context. An empty scope clears inherited filters.
- With a project, an objection enters an operator queue. Other sessions do not treat an unreviewed report as true. Only the operator may dismiss, exclude, attach or withdraw. Sharing a local annotation with the MCP client takes an explicit choice. Proposals never become corpus facts.
- A data operator can stage a time-bounded Steam sample against the current parent, replay extraction and screening records, inspect the candidate and approve specific bytes. A child digest selects a branch on restart. Selecting the parent restores the prior edition. The release export only accepts the checked base. Validation used synthetic additions and local archives. There was no new collection.
- A session can use local records from the separate reading of 405 previously held paraphrases. The optional external writer receives the current public question and up to eight screened statements with titles, dates, roles and temporary labels. Of the base notes 18,422 clear these additional filters. Prior messages, project logs, local additions and browser traces are excluded from the automated request. A maker who copies a private detail into the question is still sending it. A connected client can forward what it reads to its own provider.

## A real two-turn check

[Example](example.json) records two public Flash calls with a local challenge in between. In the first, the writer proposed a standing crop rotation and selected three of four returned references. The maker objected that the planning account did not specify simultaneous completion on a single field. The recheck removed that account. With the one-field constraint restated, the writer proposed choosing the crop for the next cycle and selected none of the four visible examples. That change may reintroduce repetitive work. The log records the writer's actual selection. Neither selection proves the draft's advice is sound. The first and second questions differ, so this is a workflow example, outside the controlled comparisons.

A clean stdio test found that a bare Python dictionary produced readable text without structured MCP content. The tools now declare an object schema. The regression runs the real client with a temporary home, checks typed responses, follows up, records a draft and challenges a source. It also checks that the operator approval tool is absent. The [optional study plan](plan.md) describes the separate controls against the general model.

## Revisiting a decision after editing a build

In the paired Honey Hop study two earlier proposals had become invalid by the last consultation. This protected the new brief but made the earlier test hard to find. The following changes came **after** that experiment. The archived responses still show the original behavior.

An explicit project_history request with a revisit ID now returns a separate historical proposal, its test, the condition for reconsideration, its earlier report ID and whether the current comparison completed the same input sequences. A follow-up record_decision can mark an earlier idea keep, revise, drop or unresolved with a reason. This supersedes the earlier proposal. The maker may point at the current complete or partial browser report. A stale, withdrawn or invented report is rejected. Repeating a path verifies events only. A maker's conclusion stays a project hypothesis.

The [stdio browser regression](../../tests/companion/test_browser.py) uses a tiny deterministic game with one incorrect outcome forecast and two visible energy mismatches. The maker records a change, edits the granted game, reruns identical inputs and asks for the earlier test. The server rejects a link to the old report. The corrected link and the new assessment survive a clean restart. Even without project storage, returning to identical game bytes after an observed edit invalidates old consultation turns.

When a maker supplies separate search terms, the question still selects the named game. A new named game in a follow-up can override an inherited game. Explicit filters remain hard constraints. Only a short English continuation with no indexable terms can reuse an earlier search without a new match. A substantive unsuccessful follow-up returns the empty result and a clarification. These are post-study conversation checks. They do not alter the sealed selections, which used explicit scopes and disabled title inference.

## Did the MCP client actually reach the model?

A separate [stdio exchange](hosted.json) used the ordinary `--hosted` launcher with one explicit request. The question asked how a first hint could clarify a rule while leaving a one-screen puzzle for the player to solve. The writer received four screened player notes and marked two as used. It suggested naming the rule and pointing to the relevant piece. It also suggested checking whether a clearer goal would suffice. Its claim that a particular rule is easily overlooked remains a hypothesis. The provider returned 217 output tokens after 523 prompt tokens in 1.46 seconds. The local peak estimate was CNY 0.002782.

The client resolved the first citation and challenged its relevance. Four references came back locally, excluding that one. No second draft was requested. This check ran after the studies. It shows a real provider path through the public MCP interface. It supplies no additional vote in the design comparison. Run `uv run --frozen python -m research.companion.hosted` without arguments to check the stored selection, request digest, citation and recheck without credentials. The separate `--live FILE` option intentionally sends one public question and costs money.

## Starting a session

The first full client check also revealed repeated screening work. The current startup path checks the original snapshot, a pinned list of decisions, a digest over every title and statement, the input files for screening and the final edition. It repeats the live screen on the few rows about to leave the server. An operator update still takes the full path. Run `uv run --frozen python -m scripts.companion.screen` to recompute all decisions independently.

[Five alternating pairs](startup.json) used new Python processes and the same four references each time. Median import, loading and first local question together took 9.07 seconds with a fresh review and 5.41 seconds with the pinned decisions. Preparing the first four outgoing rows after that took 4.81 seconds and 4.35 milliseconds respectively. The next nine local questions averaged about 28 ms in the median process in either group. These figures include imports in a Python worker. They exclude installation, stdio handshakes, vector models, external inference and browser work. They reflect one CPU host. Reproduce with `uv run --frozen python -m research.companion.startup`.
