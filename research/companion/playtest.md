# What the browser actually checked

A game maker can grant one static game folder when starting the local MCP server. The service copies the permitted runtime files to an isolated directory and hashes their names and contents. An ordinary tool invocation accepts a starting sequence or a previous report ID. It does not select a folder, remote URL, browser command, credentials, seed or spending limit. The browser gets a read-only copy, no user profile and a private network namespace. The runner disables downloads, service workers, GPU and WebGL. Keep test builds free of sensitive material. A browser isolation boundary does not certify arbitrary software as safe.

## Adapter and evidence

A deterministic turn-based HTML game exposes `window.gameQA.state()`. The return value includes integer `stage` and `turn`, `phase` set to `play`, `reward`, `won` or `lost`, and `actions` listing the legal button IDs. A matching enabled `button[data-action]` must have a visible, unobstructed center and an accessible name. Zero actions before a terminal state triggers a finding. Read the unsigned seed from the URL's `seed` parameter. The adapter describes the actual game state. Playwright clicks the actual controls.

Optional `meters` in the state can be checked against the visible text of each `[data-meter]` element. Mark just the value, without its label. An optional `data-next-phase` on a button describes the expected next phase. The check waits for the state to advance and for two animation frames. Slow transitions can still produce a mismatch. Verify the adapter and animation timing before diagnosing the game. Unannotated resource panels and arbitrary prose predictions have no numeric check.

Each sampled route is immediately repeated in a new Chromium context. The service checks every declared state hash, menu, action label, measured counter and visible text digest. A divergent replay or inconsistent shared prefix withdraws the result. The first traversal follows the requested prefix, then the first available control. Subsequent traversals try the shallowest remaining alternative, preserving menu order on ties. This is a deterministic coverage strategy. No policy attempts to imitate a human.

At every prefix the runner counts observed wins, observed losses and unresolved branches. An untested action, a broken menu or a nonterminal state at the depth limit leaves a gap. A prefix is closed to winning only when every declared continuation has ended and none wins. On a losing path that once had a winning continuation, the first closed prefix identifies the last recoverable move. The report supplies a whole winning example. A different action can change the meaning of every later input. Counts describe unique terminal histories, never player win rates.

The local report separates measurements, an interpretation, an alternative explanation, a suggested test and possible analogies. A rerun with `compare_to` repeats exact input IDs and checks matching seed, viewport, browser, driver and limits. A missing ID or earlier ending is reported as an interruption. An old report can supply inputs for a retest even after a build change retires its conclusions. New paths require a fresh exploration.

## Checks on known outcomes

- [All 256 assignments of outcomes](../../tests/companion/test_routes.py) on an eight-ending binary tree were compared with an independent brute-force computation of the last recoverable choice. The same suite checks incomplete exploration, unequal repeated routes and broken menus.
- The [actual browser test](../../tests/companion/test_browser.py) introduces a stale energy display and a wrong forecast, fixes both, and replays the same paths through MCP. It also checks hidden and unexpected actions, a nonterminal dead end, script failures, requests to an external origin, an unresponsive input and two distinct forms of instability. The first test of a random state nonce initially expected a restart disagreement. The runner observed it earlier, between reading the menu and clicking. A separate per-page nonce now tests a restart disagreement.
- In the archived noodle puzzle, [fresh browser clicks](browser-check.json) covered every five-click route starting with the second card twice. Among 85 positions in that subtree, one of the 64 endings won. The slot sequence was `22441`. Each route was clicked twice in a fresh context, for 128 starts. The results agreed with all 64 archived outcomes and the independently computed last recoverable move for each of the 63 losses. This is a selected subtree of a known example. It says nothing about other openings or a player's preferences.

The [check script](browser_check.py) uses the archived menus to enumerate the actions and a separate live readout to measure their outcomes. The [earlier timing study](../decision_evidence/timing/README.md) includes broader experiments with recorded decision trees. It supplies the historical comparator here.

## An optional search for the last recoverable choice

The two maker sessions finished before this follow-up. The six-route reports returned during authoring were partial. They did not establish the last recoverable choice. After observing this limitation we registered a [separate check](recovery-plan.md) and reused the [existing planner's ordering](../decision_evidence/probes/explore.py). A maker can now pass `goal="last_chance"` and the complete losing `start` to the same MCP tool. The search holds earlier button IDs fixed for as long as possible, prioritizes fewer changes among ties, and reuses later IDs only when legal. It stops as soon as it has verified a winning alternative and exhausted the failing continuation. Other openings can remain untested. Use the default coverage goal to check more of the interface.

[Recorded comparisons](recovery.json) used all 2,566 losses across four prior scenarios and both new final builds. The first loss and every additional trial were counted, including repeat runs. The driver saw just the menus reached. We checked each reported move, count of closed endings and winning example against the complete tree. There were zero unsupported answers. The sample includes many dependent histories from the same games. These are replays of recorded menus.

| Maximum routes including the loss | Last move verified by coverage | Last move verified by focused search | Found any win, coverage / focused | Starts including repeats, coverage / focused |
| ---: | ---: | ---: | ---: | ---: |
| 2 | 0 | 252 | 7 / 252 | 10,264 / 10,264 |
| 6 | 0 | 754 | 505 / 754 | 30,792 / 26,922 |
| 17 | 40 | 1,171 | 1,559 / 1,171 | 87,244 / 61,884 |

At six routes the focused search left **1,812 unresolved**. It had tested just the original opening in every case. General coverage tested every opening in every case. At the larger budget, general coverage found a win more often. The focused option answers a narrower question. The new puzzles contributed 38 of the 754 proofs. Of the other 716, 447 came from two variants of a flight game. No expected gain for an unseen game follows from pooling these cases.

[Four live Chromium checks](recovery-browser.json) used the same first losing sequence on both Honey Hop builds. Two broad tests ran 12 starts each and could not establish the last recoverable move. Two focused tests ran four starts each and demonstrated a legal win by changing only the last visit. These 32 browser starts are separate from the recorded comparison and the original maker sessions. The driver includes the visible button labels for both routes.

```sh
uv run --frozen python -m research.companion.recovery
uv run --frozen python -m research.companion.recovery --browser
```
