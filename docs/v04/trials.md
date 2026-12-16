# Sky Post experiments

A tiny delivery game lets us ask two different questions about AI game design. What does a maker invent with access to FunAtlas? What does it change when both makers start from the same playable game?

| Comparison | First pass | Second pass |
| --- | --- | --- |
| New designs | Each maker writes the flight rules from a common brief, three illustrations and a fixed interface. | Each maker decides what to keep or revise in its own game. |
| Shared draft | Both makers diagnose the same [working rules](../../eval/v04/trials/starter.js). The first delivery must leave those bytes intact. | Each maker independently decides what to keep or revise in the shared draft. |

The intervention combines the design dialogue, evidence tools and an independently played draft report. A difference in the final decks cannot isolate the effect of any single component. Each comparison has one generated pair. Sampling variation, the game prompt, the maker's interpretation and differences in effort remain plausible explanations. Playing both comparisons can also produce order and learning effects.

**Play first to stay blind.** The [field notes](trials/results.md) reveal the two experiments, reproduce the makers' examples and discuss where the advice fell short. The [machine-readable results](trials/summary.json) include the two browser acceptance records' version and artifact hashes.

## Play and inspect

Choose Test A or Test B. Follow the three numbered prompts. The practice card previews a real result and spends nothing. Reach 22 km by the fifth flight. After flight two, take one free card. It appears in each of the last three hands. A complete game takes six choices. The number keys count cards from the left.

Finish one round in each test to unlock the ballot. A win or a loss counts. Practice previews do not. Each tab shows progress out of six choices and a check mark after completion. Switch tabs at any time. Selecting **Vote** early offers a shortcut to an unfinished test. A completed round still counts after **Fly again**, a restart or a reload in the same tab when browser storage is available.

The question mark reopens help and the circular arrow starts over. The top menu opens a second, optional comparison. Each comparison independently randomizes its Test A and Test B labels.

After voting, **View results** opens two independently scrollable records. Narrow displays have a dedicated A/B switch. Each side has its own timeline.

* **Decisions** shows a matched replay, the maker's public notes and a separate comparison of its first and final games. The connected side includes the last successful design consultation that cited a game record. A maker can accept or reject advice. The log establishes what the maker received. A matching rule change alone cannot establish why it made that choice.
* **Dialogue** contains the maker's questions, answers, source checks and original MCP data. The amber **Post-run review** links jump to problems identified after the experiment. These [editorial notes](../../eval/v04/trials/annotations.json) match specific reply hashes and were never visible to the makers. The original calls and errors remain available. For change context requests, the viewer orders each review and developer announcement by publication time and identifies edits separately. The chronology cannot establish which build someone played or whether an update helped.
* **Playtests** lets you step through the observed moves and inspect every alternative at a verified decision.
* **Proof & prompts** contains the two actual briefs, input hashes, budgets, usage and mechanical checks.

Under **Decisions**, use **Replay the same buttons in A and B** to try one set of choices in both final games. The viewer starts with the last completed route from your pick, when available. Pick either route from either column. Both sides follow the same six card positions, counted from the left. The viewer reports the first step where distance or fuel differs and counts the sequences that deliver in just one game. When such a sequence exists you can replay an example. In New designs, identical positions can select different cards. A larger number of successful sequences alone cannot establish player preference.

Expand **Your last flight plan** for a different question within one game. What would have happened if you had taken the other free card? This uses your latest completed route for that game and weather, even after restarting. Without a completed route for that weather, the viewer labels the example. It keeps the first two flights fixed. On later flights it uses the other free card wherever you used yours and matches the remaining cards by name. If a card is missing, the plan is unavailable. Both kinds of replay run in the tab. Neither the path nor its alternative goes into a vote.

The [comparison protocol](draft-choice.md) explains the `draftChoice` fields in the [trial results](trials/summary.json). Count the number of comparable plans before interpreting any change in deliveries. For example, cards with nearly equal total wins can suit very different flight plans.

The same file also compares **button positions** separately for weather 733 and 1991. Each entry contains a `replay` example and four `deliveries` counts across all 486 complete sequences. A sequence can deliver in `both`, `leftOnly`, `rightOnly` or `neither`. The two exclusive counts sum to `replay.changedEndings`.

| Field | Left | Right |
| --- | --- | --- |
| `pairedByWeather` | Final game in archive slot 1 | Final game in archive slot 2 |
| `makers[].firstToFinalByWeather` | That maker's first delivery | That maker's final delivery |

For a single maker, `leftOnly` counts previously successful routes lost in revision and `rightOnly` counts newly successful ones. Each phase's `rulesByWeather` includes the full route totals. The original `pairedReplay`, `firstToFinal`, `rules`, `changedEndings` and `finalEndingsChangedAtSamePositions` fields remain specific to weather 733. Archive order is fixed. Test A and B are randomized in the browser.

In the same file, `calls` counts completed MCP requests and `unsuccessful` counts failed requests. A consultation can complete by asking for clarification. Read `consultationResults` to distinguish proposals from clarifications, see which turns cited records, and count drafts rejected by the feasibility check. The `alsoInspected` keys are citations that the same maker opened at some point in the study. Opening a record does not imply agreement. The event log gives the actual order.

Blinding depends on cooperation. The viewer hides the assignment through the interface until voting. Someone deliberately reading the page source can inspect the embedded records or change local progress. The server verifies the submitted pair and assignment against its catalog. It cannot certify that a person played both rounds. A protected study with recruited participants would also need server-side separation of pre-vote and post-vote data and a plan for repeat participation.

Online ballots go to the same loopback workbench. A pending submission retries automatically with the same identifier until a receipt arrives. Each ballot carries the ordered game hashes, assignment, preference and optional note through the server's verified catalog. No human votes appear in the release. The standalone HTML keeps the selection in the tab and can save a JSON copy. Browser storage policies can limit persistence.

### Inspect hosted votes locally

Run `uv run --frozen python -m scripts.studio.trial4.ballots` on the host after the first hosted submission. The read-only command checks each result against the archived builds, separates the two comparisons and counts votes by displayed letter and actual access to FunAtlas. It preserves ties and "neither" separately. The breakdown by the label assigned to FunAtlas helps identify a preference for one position. Players can switch between games. A label does not tell us which game they tried first.

The aggregate contains no notes, receipt IDs or timestamps. An operator who has the receipt shown in the player's tab can use `--note RECEIPT` locally to inspect the corresponding comment. Keep that output private. The web server offers no read endpoint. Keep browser QA on a disposable database and pass that file with `--database` when verifying the tally. No report is included in the research archive.

The unit is a saved ballot. Reloading a pending submission keeps its receipt, but a new session can create another ballot. The host has no count of unique people. These local controls do not implement recruitment, random assignment to a single exposure, consent or a human-subject study.

Identical games are valid for mechanical comparison. The [local ballot reader](../../scripts/studio/trial4/ballots.py) requires two distinct final build hashes per pair and refuses the entire catalog if either pair has identical hashes. It cannot attribute a preference between identical builds to tool access. Both released pairs have distinct builds.

## What the makers receive

Each comparison uses two empty, ephemeral Codex CLI sessions. Before either starts a model turn, the harness records its model, effort, skills, permission profile, tool inventory, prompt digests and material manifest. It checks for prior conversation history, instruction sources and reused thread IDs. The first and second passes each have a start barrier. Their wall-clock limits match at 30 minutes per pass, with cumulative limits of 64,000 output tokens and 230 commands per maker. Actual elapsed time and usage can differ. The connected maker has a 45-second startup timeout and a 180-second call timeout because design consultation can involve several model calls. Waiting counts against the same 30 minutes. Each protocol records the exact service profile digest. The [METR software study](https://arxiv.org/abs/2507.09089) motivated recording tool assignment and elapsed task time. Our two game pairs offer a much smaller descriptive comparison.

Both makers in a pair receive the exact concatenation of [creation](../../eval/v04/trials/creation.txt) or [revision](../../eval/v04/trials/revision.txt) with the [shared contract](../../eval/v04/trials/contract.txt). Both second turns use the same [revision message](../../eval/v04/trials/review.txt). The prompts let each maker choose its design problem. They require a connected maker to challenge advice, inspect a cited player account or developer change and address a numbered playtest observation. The maker may reject the advice. Wikipedia mechanics can provide additional context. This tests active, requested use of the tools. It says little about spontaneous discovery.

The audit checks that a successful consultation after report retrieval mentions the recorded step number in the question, brief or observation. A phrase such as `Step 3` is enough for this check. A mention alone cannot demonstrate disagreement, understanding or a resulting change. Read the exchange and the maker's public notes to assess those claims.

The game shell has a fixed layout, labels for counters, help, restart, accessible controls, card art and motion. The maker controls the deck, resource effects, interactions, draft, forecast, card names and instructional copy. For New designs, makers choose which shared illustration represents a card, so the art visible in a particular hand can differ. For Shared draft, the checker fixes every card name, illustration and position in all 247 possible hands per weather variant. The release audit compares every illustrated hand in both studies. This reduces visual confounding and limits the design space. The [original art prompts](../../eval/v04/trials/art-prompts.md) and the [derivative hashes](../../eval/v04/trials/web/manifest.json) document the shared inputs. The preview and automated reviewer use the same original PNG files. Both human arms use the same three compressed WebP files. The online server assigns them immutable hash-based URLs and the offline page embeds each once.

Each maker has its own isolated workspace and temporary home. The native CLI handles its existing login. A shell probe checks denial of credential paths, the service socket, database access, outside files and network access. Only the connected CLI sees the design service. A trusted sibling process holds the DeepSeek key, database configuration and cost limit. Its only report input is the authorized path for its own maker. A separate offline Chromium process receives the selected game's checked runtime and illustrations. Its model sees visible facts and legal button labels, without the maker conversation, solutions or human preferences.

### What failed before the experiment

The first v0.4 preflight obtained an inventory from a second connection even though the maker thread's own MCP client had failed. On a cold index, Codex sent two discovery requests within 20 ms. Both clients tried another handshake after 10 seconds. The first replies took about 12 seconds. Two overlapping reconnects reached the broker's three-connection limit while the original processes were still closing. A direct call through the same broker succeeded.

The harness now waits for the maker thread's own ready event before requesting the separate inventory. The startup guard fails closed after 60 seconds. This happens before the paired start barrier. The server, connection cap, prompts, game and active maker limits stayed fixed. The [successful preflight](trials/preflight.json) verified two empty contexts, inventories of zero and eleven service tools, and delivery of a non-game test record only to its intended client. The probes used zero maker turns and granted no paid calls.

## How a flight becomes evidence

1. The maker supplies a deterministic `route(seed, picks)` function. A networkless Node process checks every legal card sequence twice and exports a finite table. A separate Python verifier checks every reachable key, legal hand, counter, free choice and ending. Publication uses that table with the shared interface. The browser never executes a maker's rules program outside the isolated maker preview.
2. Each weather variant has 733 prefix states and 486 complete sequences, from three choices on each of five flights and two options for one draft. Every opening and each draft position must allow both wins and losses somewhere in its branch. Changing the draft button while keeping all other button positions fixed must change at least one ending within a game. A later button can play a different card. The [matched-plan comparison](draft-choice.md) separately checks where card identities can be held constant. Authors may keep their original rules. The mechanical checks allow identical outcomes on both sides.
3. A fresh DeepSeek Flash conversation plays one game through the real browser controls. It sees the public counters, current instruction, accessible button labels and previous exchanges in that run. The labels include the immediate resulting totals. Sighted players see the numeric changes on each card and can derive those totals from the counters. The pilot receives no screenshot and cannot evaluate visual salience. It returns a button index and a short intended effect. The request history grows by appending turns. This keeps the prefix stable for [DeepSeek context caching](https://api-docs.deepseek.com/guides/kv_cache/). Replay reconstructs the exact input digest of each accepted move and any retry. Cache hits are observed from provider receipts.
4. Only after the last move does the verifier inspect future branches. On a loss it finds the first action that eliminated every remaining win. On a win it looks for the earliest choice with an alternative that ruled out a win, then one with unequal numbers of winning continuations. It falls back to the card draft. It replays the full run, returns to the same state for every legal choice there and clicks each option. For every viable choice it also clicks one complete winning continuation. A failed click, changed state hash or wrong counter stops verification.
5. The resulting table and observations are separate from the model's design hypothesis. A loss, a surprising choice and a blocked click describe different events. The report can show that an option left zero winning continuations. It cannot identify the player's motivation. A narrow contradiction check suppresses explicit claims about a sole legal action or rejected controls when real alternative clicks disprove them. Other claims in the critique require judgment. Raw replies remain inspectable.
6. The connected maker receives its own draft report before revision. The other maker uses its own browser previews and tests. Both maker sessions end before either final playthrough starts. The final reports are diagnostic observations and cannot feed back into the submitted games.

The automated example in the viewer uses weather 733. The release summary repeats the selection independently for each weather. It uses the first sequence in left-to-right order with different win or loss outcomes. If none exists, it uses the first sequence that ends with different counters. If only intermediate counters differ, it completes the shortest such path with leftmost choices. The viewer marks the first distance or fuel difference on that route. If all counters match, it shows the all-left route and reports the match. Selection ignores service assignment. The route illustrates a case and can involve different cards at the same position.

This follows the use of [autonomous agents to compare game versions](https://arxiv.org/abs/2304.08699) while keeping the mechanical outcome narrow. A count of winning button sequences is sensitive to the order and number of displayed options. It offers no estimate of how often humans will win. A player might want a difficult but legible choice. A single preference and free-text note cannot capture the functional and psychosocial dimensions distinguished by the [Player Experience Inventory](https://www.sciencedirect.com/science/article/pii/S1071581919301302). We do not administer that questionnaire here.

## Reproduce the checks

The [runner](../../scripts/studio/trial4/study.py), [validator](../../scripts/studio/trial4/audit.py), [browser reviewer](../../scripts/studio/trial4/reviewer.py) and [viewer](../../scripts/studio/trial4/site.py) have separate entry points. From the repository root, these commands use the checked-in library, prompts and archived records. They require no paid calls.

```sh
uv run pytest -q tests/studio/test_v4_trial*.py
uv run python -m scripts.studio.trial4.release
uv run python -m scripts.studio.trial4.site --out .cache/sky-post.html
```

Use Node 22 and a host with the runtime libraries for Chromium and WebKit. The setup target installs the locked Node dependencies and both Playwright browser builds. It does not change system packages. Run the two acceptance sweeps sequentially. Each uses a temporary loopback server and a fresh private SQLite inbox. The check compares parsed JSON values from the browser exports and the stored results. Whitespace and object key order can differ. The first acknowledgement is deliberately dropped once after the write. The retry must return the same receipt and leave a single row for that ballot.

```sh
make studio-qa-browsers
export NODE_PATH="$PWD/eval/v02/node_modules"
uv run python -m scripts.studio.trial4.qa --engine chromium --out .cache/sky-qa
uv run python -m scripts.studio.trial4.qa --engine webkit --out .cache/sky-qa
```

Each engine runs the [browser checks](../../scripts/studio/trial4/qa.cjs) in two modes. The **offline** file receives the exhaustive sweep of four final decks in both weather variants. It checks 5,864 public states against an independent Python reconstruction. It also completes 48 end-to-end replays covering a win and a loss with touch, mouse and keyboard for each deck and weather.

The **hosted** sample plays one scripted round on each side of both comparisons in the initial weather, checks the three WebP responses, submits two test ballots and verifies retry and receipt persistence. Across the two modes, the suite covers eight screen sizes from a 320-pixel phone to a 1440-pixel desktop, practice previews, counters, restart, progress restoration, both preferences, ties, neither, dialogue and public notes. HTML hashes bind the two distinct pages separately. Playwright WebKit runs on Linux and provides no physical Apple device coverage.

### How long does the private viewer take to load?

With `make studio-sky` running, open another terminal in the source tree. The [startup probe](../../scripts/studio/trial4/delivery.cjs) uses a fresh Chromium profile. It visits only the local root, checks the three artwork requests and advances the tutorial once. It never submits a ballot. Use the actual loopback port if it differs from 8866.

```sh
NODE_PATH="$PWD/eval/v02/node_modules" node scripts/studio/trial4/delivery.cjs 8866
```

Each scenario repeats three times. The first tab has a cold browser cache. A second tab shares the same browser context and starts a new game. The browser must transfer the compressed HTML each time and reuse all three images on the second visit. The [Chromium network rules](https://chromedevtools.github.io/devtools-protocol/tot/Network/#method-emulateNetworkConditionsByRule) limit throughput to 10 Mbps with 100 ms latency on a desktop viewport and 3 Mbps with 160 ms latency on a phone viewport. The probe records time from navigation through loading, visible guide controls, fonts and two animation frames. The first click measurement includes browser automation overhead. These are emulated conditions on Linux. They exclude SSH negotiation and real client variability.

The [recorded page](trials/delivery.json) transferred 233,179 bytes of compressed HTML plus three images on the first visit. The figures below are medians of three trials in each condition.

| Emulated link | First tutorial, cold | First tutorial, warm | First click, cold | First click, warm |
| --- | ---: | ---: | ---: | ---: |
| 10 Mbps, 100 ms | 1,354 ms | 561 ms | 72 ms | 90 ms |
| 3 Mbps, 160 ms | 3,898 ms | 1,028 ms | 75 ms | 74 ms |

The [server concurrency test](../../tests/studio/test_studio_delivery.py) separately holds both consultation slots open, checks the response to a third consultation and requests the game and studio without releasing either slot. The server can serve static pages while both calls wait.

### New metered trials

New trials require the expanded database, Linux user namespaces, Bubblewrap, Node 22, Playwright, socat, an authenticated native Codex CLI and a trusted environment with a DeepSeek key and sufficient daily allowance. The preflight grants zero spending authority and starts no maker turn. It uses a clearly labeled non-game transport probe to check the empty handoff and scoped delivery. Each live invocation requires a fresh output directory and incurs real charges. Keep the working directory private.

```sh
uv run python -m scripts.studio.trial4.preflight --edition v04 --out .cache/sky-preflight.json
export FUNATLAS_EDITION=v04
uv run python -m scripts.studio.trial4.study --pair creation --out .cache/sky-creation --live
uv run python -m scripts.studio.trial4.study --pair revision --out .cache/sky-revision --live
```

An incomplete pair stays available for diagnosis. The harness never substitutes an arm. The archive command accepts a complete pair only and refuses to overwrite a published experiment. It recompiles each rule program in isolation and copies only the public deliverables. Command text, credentials, private model deliberation, mutable author workspaces, console logs, human notes and test votes stay outside the archive. Hashes check consistency between released files and recorded inputs. Provider signatures and external authorship attestations are outside the scope of this audit.

## Portfolio recording

The [opening screen](trials/sky-post.png) comes from an unvoted tab. The silent walkthrough uses the verified offline archive and a new tab with a fresh label assignment. A separate frame adds captions, a visible pointer and a demo-vote label. The staged route uses the same button positions in both games, preferring a sequence with different outcomes without consulting the treatment label. The automated preference is always **Both equally**. The page has no access to a real vote inbox. Playback fits the capture into at most 42 seconds. Use the delivery probe for timing measurements.

With local Chromium and an FFmpeg executable supporting H.264 and animated WebP, run `uv run python -m scripts.studio.trial4.promo --ffmpeg /path/to/ffmpeg`. The script checks the archive against both acceptance records before capture. The MP4, still image, small WebP excerpt and recording manifest stay in `.cache/v04/trials/promo`.
