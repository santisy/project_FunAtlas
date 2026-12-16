# Sky Post field notes

**Play both comparisons before reading.** This page reveals the rule changes. The randomized Test A and Test B labels in the game are independent of the archive's numbered folders.

Four fresh Codex sessions took part in two paired runs. Within each pair the makers received matching tasks, illustrations, starting files, limits and review prompts. One had access to FunAtlas and a report on its draft. These are two worked examples. There are no participant results here.

## New designs

Both makers independently arrived at a similar idea. A light ship gives **Balloon** a boost. **Bolt** can spend five fuel for a burst. The story, art and tight flight rules may have encouraged that convergence. The actual hands, thresholds and card interactions differ.

### A challenge that led to a specific rule change

1. The [maker](../../../eval/v04/trials/creation/slot-1/final/events.jsonl) asked how a short first flight could compete with the biggest immediate distance. [FunAtlas suggested](../../../eval/v04/trials/creation/slot-1/responses/001.json) storing wind for a later draft card. The maker objected that this could force a particular pick. It proposed using fuel itself as weight.
2. The maker inspected two cited reviews. One [Fate Hunters account](../../../eval/v04/trials/creation/slot-1/responses/005.json) expressed frustration with a bad draft. Its appraisal was disputed during screening. A [Fights in Tight Spaces account](../../../eval/v04/trials/creation/slot-1/responses/008.json) favored randomized drafting. The [first delivery](../../../eval/v04/trials/creation/slot-1/draft/summary.md) explicitly limits how far the second opinion can transfer to a deterministic draft.
3. The [draft pilot](../../../eval/v04/trials/creation/slot-1/draft/player/report.json) won. The verifier still found a choice worth examining. After four presses of the second button, the ship had 11 km, eight fuel and two flights left. Every visible button worked.

| Step 5 in the first draft | Distance after the click | Fuel after the click | Winning final choices |
| --- | ---: | ---: | ---: |
| Sun Sail, chosen | 15 km | 9 | 2 of 3 |
| Fuel Stop | 13 km | 9 | 0 of 3 |
| Bolt | 19 km | 3 | 2 of 3 |

4. The automated critique suggested testing a clearer display of the resulting counters. The maker argued that the tank cap made Fuel Stop a poor choice even with perfect information. The [next consultation](../../../eval/v04/trials/creation/slot-1/responses/011.json) proposed testing the cap interaction. Its claim about the display needs qualification. The accessible labels include resulting totals, while the visible cards show changes alongside the current counters.
5. The [maker chose](../../../eval/v04/trials/creation/slot-1/final/summary.md) a tow. At eight or more fuel, Fuel Stop spends eight to travel seven kilometres. In the same state, that leaves the ship light enough to catch a strong Tailwind. The name may make the cost surprising. The exact rule came from the maker. The exchange records a disagreement and a follow-up, without establishing that access to FunAtlas was necessary for the idea.

The [independent maker](../../../eval/v04/trials/creation/slot-2/final/summary.md) also found a use for excess fuel. Its Balloon spends a full tank of nine fuel to fly nine kilometres.

### Replaying the makers' examples

Use weather 733 and number the buttons from the left. The third button press picks a free card. Each row compares a single maker with its own draft.

| Maker | Six choices | First version | Final version |
| --- | --- | ---: | ---: |
| With FunAtlas, alternative at Step 5 | 2 2 2 2 2 2 | 17 km | 24 km |
| With FunAtlas, actual draft flight | 2 2 2 2 1 1 | 22 km | 22 km |
| Independent | 1 3 1 3 2 3 | 20 km | 27 km |

On the first weather, the connected maker added 19 winning sequences and the independent maker added 63. Neither lost a previously winning sequence. On the second weather, the connected revision added 16 and lost two. The independent revision added 63 and lost none. These counts do not measure how likely a person is to find a route or enjoy it.

### Friction in the dialogue

The maker's [first search](../../../eval/v04/trials/creation/slot-1/responses/002.json) and [retry](../../../eval/v04/trials/creation/slot-1/responses/003.json) both included `channel` inside the search filters. The search schema rejected that field both times. The next request omitted it and returned four leads. The [second consultation](../../../eval/v04/trials/creation/slot-1/responses/006.json) requested clarification after two proposed comparisons failed feasibility checks. A [follow-up](../../../eval/v04/trials/creation/slot-1/responses/009.json) returned a testable suggestion. All attempts remain in the archive.

## Shared draft

The first deliveries preserve the [same playable game](../../../eval/v04/trials/starter.js) byte for byte. In weather 1991, Glide followed by Sprint leaves 8 km and three fuel before the pick. Storm Run then has zero winning continuations out of 27. Reverse the opening and it has five. The ship has the same fuel and one extra kilometre.

The [first consultation](../../../eval/v04/trials/revision/slot-1/responses/001.json) proposed showing the reachable distance of each free card. It cited no record. The maker objected that revealing the best finish might give away the choice. [FunAtlas then suggested](../../../eval/v04/trials/revision/slot-1/responses/006.json) hinting at a pair of plays. The maker [opened both reviews](../../../eval/v04/trials/revision/slot-1/responses/007.json) behind that suggestion. One player disliked apparent choices that steered them toward a single option in *Knock on the Coffin Lid*. Another wanted to see more of the route ahead in *Vault of the Void*. These are different games and problems. Neither account establishes how much guidance someone needs in Sky Post.

The [pilot](../../../eval/v04/trials/revision/slot-1/draft/player/report.json) flew in weather 733. Two Glides left the ship at 6 km with six fuel. At Step 3 the pilot kept Tailwind. It lost the round. The verifier confirmed that the draft was the first choice that ruled out every win. Both buttons worked.

| Card kept at Step 3 | Winning continuations | Total continuations |
| --- | ---: | ---: |
| Tailwind | 0 | 27 |
| Storm Run | 7 | 27 |

The critique suggested showing those counts to players. The [maker challenged](../../../eval/v04/trials/revision/slot-1/final/events.jsonl) that interpretation. The pilot had used the advertised Tailwind → Glide combination in a breeze, then Sprint. It finished at 21 km with five spare fuel. Could a stronger Sprint turn that saved fuel into the last kilometre without making the draft irrelevant?

**The service missed part of this question.** The [third consultation](../../../eval/v04/trials/revision/slot-1/responses/009.json) rejected an initial calculation during feasibility checking. The returned answer proposed testing how to explain a mandatory fuel event. The supplied game has no such event. Fuel costs depend on the cards played. The proposed comparison held the revised rule fixed, so it could not test whether changing the rule would remove a meaningful draft choice. A completed, reproducible conversation can still give poor advice.

### What each maker changed

The [connected maker](../../../eval/v04/trials/revision/slot-1/final/summary.md) rejected showing win counts. It doubled Glide's fuel gain, capped by the tank, and gave Lift a one-kilometre bonus for playing Glide next. The [independent maker](../../../eval/v04/trials/revision/slot-2/final/summary.md) let Lift bank distance for Sprint or Tailwind. Its Storm Run can recharge at low fuel.

**Both makers increased the Tailwind bonus to three kilometres.** Both made the pilot's losing sequence succeed, even though only one received the report. Both kept a winning path available after all nine opening pairs with either draft card, on both weathers. Just one of 27 continuations now delivers after two Glides and Tailwind in weather 733. It remains a demanding choice.

| Example in weather 733 | Six choices | Shared original | With FunAtlas | Independent |
| --- | --- | ---: | ---: | ---: |
| Actual draft flight | 1 1 1 3 1 2 | 21 km | 22 km | 22 km |
| Independent maker's example | 3 1 1 3 1 3 | 21 km | 23 km | 22 km |

The shared draft removes one visual confound. All 247 playable hands in each weather retain their names, illustrations and order. In New designs, the same original images were available to both makers, but the order or choice of illustrations differs in 238 of 247 hands in weather 733 and 220 in weather 1991.

## What can be counted

For each game and weather there are 486 complete sequences. Compare each maker with its own first delivery. The counts in parentheses give newly successful sequences and previously successful sequences lost in revision. For example, the connected New designs game gains 16 routes and loses two in weather 1991, a net gain of 14.

| Study | Weather | With FunAtlas, first → final | Independent, first → final |
| --- | ---: | ---: | ---: |
| New designs | 733 | 179 → 198 (+19, −0) | 173 → 236 (+63, −0) |
| New designs | 1991 | 173 → 187 (+16, −2) | 116 → 179 (+63, −0) |
| Shared draft | 733 | 53 → 134 (+81, −0) | 53 → 113 (+66, −6) |
| Shared draft | 1991 | 57 → 141 (+84, −0) | 57 → 118 (+65, −4) |

Now compare the two **final** games at the same six button positions. Each sequence belongs to one of the first four outcome columns. The last column sums the two cases where only one game delivers. In New designs the same button can play different cards.

| Study | Weather | Both | With FunAtlas only | Independent only | Neither | Final outcomes differ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| New designs | 733 | 107 | 91 | 129 | 159 | 220 |
| New designs | 1991 | 85 | 102 | 94 | 205 | 196 |
| Shared draft | 733 | 77 | 57 | 36 | 316 | 93 |
| Shared draft | 1991 | 84 | 57 | 34 | 311 | 91 |

One of the 36 independent-only deliveries in Shared draft weather 733 is 1 1 2 1 1 3. Both sides play the same cards. The final Storm Run yields a total of 20 km on the connected side and 22 km on the independent side. The [independent recount](../../../tests/studio/test_v4_trial_outcomes.py) enumerates the button combinations directly from both archived charts for each weather.

### Generation records

The [New designs protocol](../../../eval/v04/trials/creation/protocol.json) and [Shared draft protocol](../../../eval/v04/trials/revision/protocol.json) have identical CLI settings and service profiles. The study started on December 15, 2026 UTC. On each pass the runner submitted the two tasks less than one millisecond apart. Provider scheduling may differ. The archive's first slot happened to receive the service in each pair. The browser randomizes A and B separately.

| Study | Maker | First pass, seconds | Revision, seconds | Output tokens | Commands | Browser previews |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| New designs | With FunAtlas | 525.44 | 206.75 | 23,986 | 46 | 6 |
| New designs | Independent | 465.05 | 197.12 | 21,706 | 64 | 5 |
| Shared draft | With FunAtlas | 113.02 | 177.65 | 9,691 | 15 | 7 |
| Shared draft | Independent | 63.80 | 210.21 | 8,560 | 18 | 8 |

Both connected makers opened the requested draft report. The automated audit verifies a subsequent consultation mentioning the recorded step number. The descriptions of disagreement above come from reading the exchanges. A step mention alone cannot establish a challenge or a change in design. Together the makers completed seven design consultations, four searches, three source inspections and two report reads. Six consultations returned a proposal, one returned a clarification, and three cited records. All four distinct cited reviews were inspected. Neither independent maker had service access.

Four additional service requests failed. In New designs the service rejected two searches. In Shared draft it rejected a [search filter](../../../eval/v04/trials/revision/slot-1/responses/002.json) and a [record request without keys](../../../eval/v04/trials/revision/slot-1/responses/005.json). Both makers recovered without intervention. Six shell commands also exited unsuccessfully over the four sessions. Command hashes and exit codes are recorded. Their intent cannot be reconstructed from these fields.

The monitoring shell for New designs exited with status 143. The sealed trial process was in a separate session, continued uninterrupted and returned zero. Neither experiment replaced a maker or reran a generation. The two pilots on the first drafts split one win and one loss. Each of the four separate final pilots won. All six runs had six verified clicks and complete replays. No final diagnostic was available to a maker before delivery.

### Model usage and browser checks

These counts cover the responses with recorded DeepSeek usage. A single consultation can require several completions for planning, writing and checking a suggestion. This table excludes maker inference. It cannot determine an account balance or costs for network requests without receipts.

| Work | Completions | Input tokens | Cached input | Output tokens |
| --- | ---: | ---: | ---: | ---: |
| Design consultations | 25 | 37,804 | 11,136 | 5,583 |
| Pilot choices | 36 | 28,141 | 19,840 | 667 |
| Playtest critiques | 12 | 21,158 | 7,808 | 2,794 |

[Chromium 160.0.8195.19](chromium.json) and [WebKit 27.2](webkit.json) recorded matching hashes across engines for each artifact. The standalone and hosted pages have different hashes. Each engine checked 5,864 states and 48 complete touch, mouse or keyboard flights in the standalone file. The hosted sample completed a scripted round in each final game under the initial weather. Across the two modes, each engine recorded 352 layout checks and zero browser errors.

Each hosted run used a throwaway inbox. The parsed JSON exports matched the stored ballot values. The check allows differences in JSON formatting. A deliberately lost acknowledgement caused a retry that preserved the original receipt and saved no duplicate. Each engine finished with two temporary ballots across three successful posts.

See the [recomputed summary](summary.json) for both weathers, ordered comparisons, full route counts, usage by task and exact browser hashes. The archived maker notes are public decisions. They contain no private model deliberation.
