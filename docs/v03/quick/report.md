# FunAtlas v0.3 · Midnight Noodle Club · One Round

15 December 2026. This report contains spoilers. Play both hands before reading if you want a blind comparison.

**Both games end after exactly five card selections.** Four choices are available from the first play to the last. Use Restart in the upper right whenever you want to start the active hand over. Replay also works at the end. A participant can switch hands at any time and can vote after visiting both, even before either hand ends.

## How the guided viewer works

The viewer highlights both orders, then the two serving lines on every card. A single tap previews the meal for both cats. Only the selected card stays lit. The preview names both servings and shows the menu before and after the tap. The numbers mark fixed positions on the table. The cats keep their servings when the menu changes. On the last play, the preview omits the next menu. The question mark opens the guide again using the current hand. At the end it uses the opening example and restores the result when dismissed. A player can skip the guide or step back. The guide remembers completion separately for each game in the current tab.

This teaching layer was added to the shared viewer after the original maker runs. The archived prompts, rule code, model exchanges and automated playthroughs describe the two submitted games. Neither maker designed this layer. Both games share the new controls. The underlying study ID and previous votes remain intact. The interface changed, so take care when comparing feedback from before and after the change.

## What changed

Two new, isolated Codex CLI contexts started with the same two English instructions, three immutable images, preview capability and budget. Neither received the prior game or any other maker's files. One maker had access to FunAtlas and had to consult and challenge it. Each maker delivered a draft, reviewed its own decision and submitted a revision. The connected maker also received a separate browser player's draft report. That player ran again after the final submission. The game files stayed fixed after submission.

The browser randomizes which game is called A. The slot numbers below identify recorded builds only. This study has a separate pair ID and ballot namespace from the earlier campaign. Both games use the same illustrated source sheets. Each maker chose different framing, card layouts and cues. The comparison tests the full workflow. It cannot isolate the effect of an individual rule, model answer or layout.

| Build | First-turn decision | Revision |
| --- | --- | --- |
| Slot 1 · Trade with the spoon | Serve the chosen ingredient to one cat and the spoon to the other. The card and spoon trade places. | Green checks identify new matches. Extra servings are muted. |
| Slot 2 · Swap neighbors | The selected card feeds Miso. Its right neighbor feeds Nori. The two cards swap. | Labels identify extras and warn before a cat receives a second extra. |

Both have fixed puzzles. The 128 seed inputs test reset and interface consistency. They do not represent 128 different scenarios.

## What the service contributed

Slot 1 made zero FunAtlas calls. Slot 2 made six successful calls, including three DeepSeek Flash consultations, one search, one evidence lookup and one draft handoff. The maker inspected `vault-patch06-v3-04`, a Vault of the Void change involving a card preview. This gave the maker a reason to ask about visibility. It supplies no evidence of player preference for either ramen puzzle.

The first consultation proposed showing the recipes on each card. The maker challenged whether the goals and consequences would be legible on a phone. The second answer moved the goals to the bowls, leaving each card to preview two servings. In the third exchange the maker challenged the reviewer's emphasis on the final swap. The maker adopted earlier warnings across the hand instead of the suggested marker restricted to play three.

The automation lost its five-click draft run and won its five-click final run. Both runs replayed exactly. The action sequences differed, and the two runs cannot establish that the revised design caused the win.

### Check the third decision

Replaying Egg then Scallion in slot 2 leaves 16 possible endings per third choice. The browser player chose Egg next in the draft. Its recorded loss became unavoidable on that third play. The two earlier choices still allowed a win.

| Third choice | Winning continuations | Losing continuations |
| --- | ---: | ---: |
| Fish cake | 2 | 14 |
| Egg | 0 | 16 |
| Chili | 3 | 13 |
| Scallion | 0 | 16 |

Fish cake gives an extra to each cat while preserving a winning swap. Egg gives just one extra but removes all winning routes. A warning about extras does not solve the puzzle for the player. See `slot-2/probe.json` and `slot-2/continuations.json` for the observed screen and enumerated outcomes.

### A reviewer mistake caught after delivery to the log

The final critique claimed that only one action was legal and a second action was rejected. Four separate clean browsers replayed the same first four moves and clicked a different final card. All four inputs executed. Cards 1 through 3 lost and card 4 won. The warning was visible before the click.

The viewer shows the verified results first and keeps the mistaken feedback in a labeled disclosure. The Studio handoff excludes that feedback. The raw report and its original digest remain available. For future runs the player provides legal counts and accepted outcomes to the reviewer. A narrow language check withholds explicit contradictory single-option or rejection claims in MCP delivery. It cannot verify arbitrary judgments about strategy. See `slot-2/decision-check.json` and `scripts/studio/quick_review.py`.

## Behavioral checks

| Check | Slot 1 | Slot 2 |
| --- | ---: | ---: |
| All legal prefixes including the start | 1,365 | 1,365 |
| Completed sequences | 1,024 | 1,024 |
| Ended on play five | 1,024 | 1,024 |
| Winning / losing sequences | 30 / 994 | 30 / 994 |
| Opening choices with a verified win | 4 / 4 | 4 / 4 |
| Browser seed walks / legal transitions | 128 / 640 | 128 / 640 |
| Invalid input checks | 768 | 768 |
| Mouse, touch and number-key win and loss routes | 6 / 6 | 6 / 6 |
| Opening viewports / follow-up button checks | 9 / 320 | 9 / 320 |

Sequence counts are exhaustive over the public opening. They say nothing about how often a person will win. Each maker also ran a separate Node verifier. Some development commands returned nonzero statuses before completion, one in slot 1 and two in slot 2. The public event logs preserve those statuses and command hashes. All final Node, browser and service checks passed.

Chromium 160 and WebKit 27.2 completed both games in the private viewer at desktop and phone sizes and in the standalone file. They compared each opening preview for card 1 with the actual menu after a tap. They also checked previews for card 4 at the opening, card 2 mid-hand and card 3 on the last play, help after the result, restarting each hand in isolation, switching mid-hand, early ballot access, a replay that leaves the other game alone, both prompts, original calls, replay digests and the disputed review. A Chromium warning in the first pass exposed a focus request from read-only replay frames. The read-only copy now omits the final focus request. Interactive game code is unchanged. The final runs recorded zero console or page errors.

The ballot tests used disposable inboxes. Dropping one acknowledgement caused an identical retry and exactly one stored row for the submission. The two distinct votes per engine matched their downloaded exports. No synthetic ballots were sent to the hosted inbox. The final deployment smoke test played ten moves in each browser, opened the ballot, checked Studio and never submitted. The WebKit checks ran on Linux. Safari on macOS and remote SSH clients were outside the test scope.

The Studio suite passed 175 tests with 92% statement coverage for `funatlas.studio`. The source, UI assets, SHA-256 checks, logs and test records ship separately from personal ballots.

## Reproduce without model calls

Use the setup in README.md. Linux user namespaces, Bubblewrap, Node 22 and the Playwright browser dependencies are needed for gameplay checks. Install WebKit separately for the second engine.

```sh
python -m scripts.studio.quick_release
for slot in slot-1 slot-2
do
  python -m scripts.studio.quick_qa --slot "eval/quick/trial/$slot" \
    --plan "docs/v03/quick/$slot/plan.json" --out ".cache/verify/$slot"
done
python -m scripts.studio.quick_review --slot eval/quick/trial/slot-2 \
  --out .cache/verify/decision-check.json
python -m scripts.studio.diner_check --quick --engine chromium --out .cache/verify/browser
python -m scripts.studio.diner_check --quick --engine webkit --out .cache/verify/browser
pytest -q --full tests/studio --cov=funatlas.studio
```

`eval/quick/trial/protocol.json` records the matched inputs and tool assignments. `eval/quick/trial/slot-*/` contains the immutable build files and public exchanges. `docs/v03/quick/browser/` binds the browser checks to the exact online and offline HTML. The single-round release command compares these hashes and fails on stale evidence. The archived campaign remains reproducible separately.
