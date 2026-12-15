# FunAtlas · Wispwood playtest

**Play before reading.** This report identifies the development conditions. Test A and Test B are assigned locally for each pair, so a letter in one session carries no meaning in another.

## Question and scope

Can an AI game developer consult a game-design research service, challenge its advice and turn it into a playable decision? We supplied the same English brief and three illustrations to independent Codex contexts. One context in each pair had eight read-only FunAtlas tools. The other had none. Both started with a blank game directory apart from the same PNGs.

The pilot offers a concrete reason to check the finished game. The build with **60** legal ways to end the opening turn had just **one** best result on two visible measures. The build with **43** ways had a real tradeoff on those measures. Counting playable cards or drawing a larger hand alone would have missed this distinction.

No human votes are included. The browser tests establish that the recorded games respond to input and that their results can be reproduced. Two pairs under one brief cannot identify a general effect on fun.

## What was held constant

| Input | Shared setting |
| --- | --- |
| Design | An original fox courier deckbuilder with three gates, night pressure and a deck decision after each of the first two gates |
| Author | Codex CLI 0.177.4 with `gpt-6.3-astra` at high reasoning effort, provider fallback disabled |
| Starting files | One background, one transparent courier and a six-panel card sheet. All three original illustrations were generated once for this experiment. |
| Budget per author | One task, 1,500 seconds, 44,000 output tokens and 180 shell executions as ceilings |
| Tooling | Node 22, Python 3, the same offline Chromium preview tool and the same built-in skill inventory |
| Isolation | Separate Linux namespaces, home, scratch storage, project and ephemeral thread. No shared game code or prior conversation. |
| Comparison | One randomized author slot has the FunAtlas stdio server. Player-facing labels are randomized again, independently of slot order. |
| Play | Default seed 733, identical host controls, optional vote stored locally, no analytics |

The identical prompt asks both authors to look for research tools, use them when available, question the initial interpretation and check a mechanism. This tests **prompted access and use**. It says little about spontaneous discovery. Access to retrieved information, extra tool descriptions and time spent querying are part of the intervention. The budgets set the same upper limits. They do not force identical consumption or model sampling.

The API client checked zero prior threads and turns, no custom instructions, a matching tool inventory apart from FunAtlas, and matching request and artwork digests. The trusted CLI could use a read-only login to reach the provider. A separate preflight checked that its game-writing shell could not read that file, the project repository, the PostgreSQL connection or the transport sockets. Rendering ran in another offline sandbox. The game files use no external services.

The brief's raw SHA-256 is `652ea5135f2e353fa9331d4238e0b367400c8ceb8117af8625c5a0c6ab9dd738`. The shared submission digest is `6b0ce41f7edf1d7196e922f97c31ec02661ffe896e7e72bf48769ceaaab7354f`. It covers the text and the image paths in order. Each protocol also records the individual PNG byte hashes. The CLI re-encodes the input for its user-message event, so the recorded event digest is compared across authors separately. These local logs support inspection and replay. They are not a third-party attestation.

## What happened during development

The attempt ledger records four paired starts. The first lacked the bundled CLI tool host. The second stopped when the recorder rejected a control-side MCP event. Its original type was lost. Both stops happened before either side left game files. The recorder now distinguishes built-in resource discovery from successful calls to FunAtlas.

The third produced the two games served in the pilot. Both original HTML files and winning and losing routes survived when the execution session exited with status 143. There are no final completion or token receipts for this pair. The games remained unedited. An independent, common Node harness and the external browser checks verified the retained bytes. The fourth attempt used the same brief, tools and limits in new contexts with incremental log checkpoints. It was kept separately to avoid changing an active playtest.

## Pilot findings

| | Codex alone | Codex with FunAtlas |
| --- | --- | --- |
| First gate | Mossbell Grove | Willow Hollow |
| Play structure | Echo repeats the next card. Ward also strengthens a movement card. | Exact landings return energy and restore Light. Ward enables a longer movement. |
| Deck change | Trade a pair for two copies of a gift | Replace one copy and start the next gate with the gift |
| Winning path length | 83 actions | 64 actions |
| Losing path length | 7 actions | 4 actions |
| Opening sequences | 43 | 60 |
| Distinct outcomes on the two measures | 19 | 26 |
| Undominated outcomes, as steps and remaining Light | (16, 16), (14, 20) | (13, 20) |
| Browser actions across 128 seeded walks | 2,998 | 2,338 |
| Rules-only actions across 1,024 seeded walks | 28,370 | 20,635 |

The measurements above enumerate every legal sequence through the first **End Turn**, including the option of ending immediately. An outcome is undominated if no other sequence achieves at least as many steps and at least as much Light, with a strict gain in one. We independently repeated the enumeration after reloading.

- In Mossbell Grove, Moon Echo followed by Swiftpaw reaches 16 steps with 16 Light. Lightveil, Moon Echo and Tailwind reach 14 steps with 20 Light.
- In Willow Hollow, Moonveil followed by Wayfinder lands exactly on the first wisp. That refund makes Fox Dash affordable, producing 13 steps with all 20 Light. This route wins on both measures in this opening. Discovery of a powerful combo could itself be satisfying. The same pattern, once learned, could reduce replay variety.

These measures ignore future card order, information, aesthetics and discovery. The gates have different lengths. Higher raw step counts across two different games carry no direct quality interpretation.

## What the tools actually checked

The pilot logged seven FunAtlas requests. Six succeeded, including a challenge to the opening-hand hypothesis, an evidence inspection, two probability calculations and a turn trace. One early trace request failed validation and the corrected call succeeded. Replaying the seven requests through a separate CLI without model inference reproduced all six successful result digests and the failure status.

For the ten-card thought experiment with two setup cards and two payoff cards, three energy covers the intended pair. Under a uniform draw without replacement, 146 of 252 five-card hands contain a payable pair. The six-card case has 155 of 210. Guaranteeing one of each gives 56 of 56. These are conditional calculations under hypothetical draw rules. Both games deliberately constrain the opening deal.

The separate turn model exposes an ordering problem. Spending one energy on defense first leaves only two for a one-plus-two sequence. The first choice loses that route. Its final action fails two steps later. In the actual game the dash can be played without setup, and an exact landing can refund energy. A trace of simplified prerequisites cannot establish what happens under those additional rules. Running the real game surfaced the refund route above.

The next useful experiment would keep a game fixed and vary only that opening incentive. Ask whether players discover the refund and whether they still explore alternatives on a second run. Record both behavior and a direct account of why they chose it. A unique best line on two counters leaves both interpretations possible.

## Independent repeat

The two new authors both finished their single assigned task. The MCP-enabled author made eight successful research calls, including four design consultations, an evidence inspection, two opening-hand comparisons and a turn trace. The control made two built-in resource discovery requests and zero FunAtlas calls. Both made 24 successful preview calls. Each source file, input hash, inventory and return status is retained with its own slot. The log records failed shell commands as well as successful ones.

| Retained measurement | Codex alone | Codex with FunAtlas |
| --- | --- | --- |
| First gate | Briar Gate | Willow Pass |
| Time in the task | 871.86 s | 871.41 s |
| Reported output tokens | 31,455 | 30,268 |
| Shell executions | 31 | 26 |
| Opening policy | Fixed hand, followed by a rule that seeks at least two movement options in fresh hands | A sprint and a protective combination, with variation in the fifth slot |
| Deck progression | Add two gift copies and draw one in the next opening | Permanently upgrade both copies of one existing card type |
| Saved winning sequence | 53 actions | 63 actions |
| Saved losing sequence | 3 actions | 53 actions |
| Opening sequences | 51 | 92 |
| Distinct outcomes on the two measures | 24 | 29 |
| Undominated outcomes as steps and remaining Light | (13, 11), (11, 16), (6, 20) | (15, 16), (11, 18) |

The selected win and loss traces demonstrate reachability. One loss follows a long run and another repeatedly ends the turn, so their lengths say little about difficulty. Both new games have multiple undominated opening outcomes. The game with more possible sequences again has fewer immediate tradeoffs. This is an exploratory observation based on very few examples.

A useful objection came up twice. Even a guaranteed pair can become unavailable after a seemingly sensible first move. In the repeat, the explicit turn trace modeled a defense costing one, a setup costing one and a payoff costing two against a budget of three. It correctly flags an energy shortfall at action three and the loss of that option at action one. In the released game, the payoff card can also be used on its own, and a different combination remains available after defense. The simplified model describes a specific plan.

The new twelve-card comparison gave 344 of 792 playable five-card hands, 532 of 924 six-card hands, and 120 of 120 fixed-pair hands. The author retained a five-card hand. The untreated author also constrained the opener. This convergence matters when assessing the value of the tool. A plausible alternative explanation is that the same brief and art already push a capable model toward similar first-turn protections. A second pass through the frozen research service reproduced all eight successful CLI result digests.

## Technical checks

Across the four games, Chromium 160.0.8195.19 completed **24 end-to-end routes with 990 real button inputs**. Each game reached both terminal outcomes using a mouse, touch and keyboard. On each route, the visible state after every input matched a separate deterministic replay. All six tested viewport sizes, from 320 × 585 to 1440 × 844 game pixels, exposed each enabled opening action with an unobstructed center. Separate motion-enabled checks covered sound controls, help, cancellation, restart and replay. Phone results use browser emulation.

Seeded browser walks covered 512 runs, 10,056 legal transitions and 10,568 illegal-action checks. The repeat contributed 2,064 legal transitions for Codex alone and 2,656 with FunAtlas. The walks detect illegal mutations, nontermination, state drift, invalid stages and stranded turns. They do not serve as player stand-ins. The recorded paths also show at least one way to win and lose each game on the shared default seed. They give no guarantee for every possible seed.

The pilot and the repeat use the same switching interface. Each sandboxed game retains its own live document. No vote or note is submitted to a server. The export identifies the original game hashes, randomized assignment, selection and optional free text. Test votes were generated in disposable browser contexts and are excluded from the results. A user can inspect the embedded source to identify the condition, so the interface supports casual blinding only.

## Decision

The engineering result is a working path from a design question through evidence and simplified rule checks to tests of a finished game. The pilot's refund route shows why the last step matters. A next version of FunAtlas should accept a developer-supplied game state and legal-action interface, then look for counterexamples to a proposed rule under the actual interactions. The browser enumeration in this project is a small, auditable example of that approach.

A human evaluation should use multiple briefs and independent builds, keep starting material and budgets matched, rotate which game is played first, and decide the primary preference question before testing. Record technical failures separately from preference, allow ties and neither, and ask about exact decisions while memories are fresh. Treat builds as independent experimental units when assessing developer performance. Many people playing the same two games would still only compare those two implementations. No participants were recruited and no human duration or preference was estimated.

The source archive includes the original brief under `eval/v03`, the pilot evidence under `eval/v03/pilot`, the repeat records under `docs/v03/results` and the reproduction steps in `docs/v03/verification.md`. The earlier Tidepost rule toggle belongs to a separate mechanism study and contributes no outcomes here.
