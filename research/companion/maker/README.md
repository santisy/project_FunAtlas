# Honey Hop maker check

**Spoilers below.** [Play the two versions](../../../scripts/companion/demo/README.md) and vote before reading the comparison. This page describes one pair of agents. It includes no player votes.

[Prospective plan](plan.md) · [Common starting instructions](draft.txt) · [Common review](revise.txt) · [Art reference](game/reference.png) · [Public checker](game/check.cjs) · [Counts](results.json) · [Archived games and exchanges](sessions.json.gz)

## What changed?

Two fresh Codex CLI 0.177.4 sessions used the same GPT-6.3-astra configuration, starter, time limits, local commands, screenshot tool, public rule checks, art and review opportunity. Both had to score after three flower visits, keep every flower available and leave the shared interface intact. Slot 2 alone had access to the local FunAtlas MCP server. These slot numbers identify the archived sessions. The demo randomly assigns the two builds to **Test A** and **Test B** in each browser comparison. The assigned prompt explicitly encouraged consultation if available. This is a test of integration under direction. It cannot estimate unsolicited adoption.

| Check | Slot 1 without FunAtlas | Slot 2 with FunAtlas |
| --- | --- | --- |
| Rule | Collect exactly nine drops. The chosen flower offers one fewer drop and each other flower offers one more on the next visit. | Collect exactly six drops. After each pick, the chosen flower and its named partner swap the amounts they will offer next. The jar keeps the honey already collected. |
| Revision | Explained the second visit's preview and why an earlier choice could leave too little space. | Added the remaining amount at the second pick and identified a missed final choice after scoring. |
| Draft and review wall seconds | 275.19 + 100.01 | 329.46 + 153.59 |
| Cumulative output tokens | 12,236 | 15,777 |
| Screenshot tool calls | 24 | 20 |
| Generic MCP discovery calls | 4 | 0 |
| FunAtlas calls | 0 | 15 successful, 0 failed |
| Nonzero editing command exits | 1 | 4 |
| Outcomes of all 27 move sequences in each build | 7 wins, 20 losses | 7 wins, 20 losses |
| Outcomes changed by revision | 0 of 27 | 0 of 27 |

Three flower choices on each of three visits give 3 × 3 × 3 = 27 possible sequences per build. Different sequences lose under the two rules. In each build two of nine opening pairs have no winning finish. Every first flower still has a winning continuation. The counts describe button paths. They cannot estimate difficulty for people.

## What did the maker ask?

The agent in Slot 2 asked FunAtlas three design questions. The quotes are verbatim excerpts from its [recorded `consult_design` calls](sessions.json.gz). Each is followed by a summary of the agent’s decision.

### 1. What should a flower button show?

> “In a deterministic three-pick puzzle, how do I make an opening tradeoff between drops now and changing the next flower yield visible, without prescribing the next move?”

The agent challenged a *Card Quest* reference. A hidden requirement for entering an area told it little about how far ahead to preview a flower pick. FunAtlas left that report out of the next search. The agent chose to show the honey gained now and which two flowers would swap amounts for the next visit.

### 2. Can players tell when six drops are out of reach?

> “Can showing the per-visit bounds and swap partner help players anticipate a shortfall or overflow without revealing the answer? What should a first-time test check?”

Each flower gives one to three drops. Picking one drop twice leaves the player needing four on the last visit. Picking three twice leaves the player needing zero. Neither is possible. The agent kept the range visible and proposed asking five new players to predict the amounts after a swap. That player test has yet to run.

### 3. When should the game reveal a missed move?

> “In Honey Hop the same six browser routes had unchanged outcomes after adding a remaining amount and naming missed last flowers. How should I assess the difference between a clear hint and giving away the puzzle, given that the routes cannot measure comprehension?”

The agent kept the remaining amount visible on the second pick. After a loss, the game names a winning last flower only if one was available.

The browser replayed six sequences twice on each version of the agent’s build. Both the draft and the revision had two wins, four losses and 15 unexplored branches in this check. Our later, independent check covered all 27 sequences. Neither check measured whether players understood the hints.

### What did FunAtlas contribute?

The recorded tools are three consultations, two inspections, one challenge, three history reads, one brief, three decisions and two browser checks. The maker supplied the design reasoning. The local server returned evidence and measured paths. **No DeepSeek writer was enabled in either maker run.** A [separate live provider check](../hosted.json) shows how an explicit hosted request is recorded. Nothing here identifies which change the maker would have made without a conversation.

## How to check it

Use the checkout and `uv`. The first command checks the archive without calling Codex. The next two need the [Linux browser setup](../../../scripts/companion/README.md#playtest-a-build).

```sh
uv run --frozen python -m research.companion.maker.evidence
uv run --frozen python -m research.companion.maker.evidence --browser
uv run --frozen python -m research.companion.maker.interface
```

The [verifier](evidence.py) binds the submitted source, public messages, tool arguments, response hashes, starting material and outcomes. The final event list includes draft events. Count it once. The archive omits private reasoning and credentials. Editor commands are represented by digest, status and exit code. A full command transcript cannot be recovered from a digest. Both coding agents reported simulated checks. A direct browser launch was unavailable inside one editing session. Both had the same separate screenshot tool.

After sealing the builds we replayed all 27 sequences twice on four builds (a draft and a final build per agent), for 216 browser starts. The [keyboard and touch check](interface.cjs) independently calculates each offer from the rules, checks the visible amount, button text, target, history and final arithmetic, and measures clipping of rendered text. At six sizes per build, 648 keyboard paths passed. We also exercised help, restart and phone taps. The narrowest viewport, 320 × 568, needed 59 or 97 pixels of vertical scroll in the final versions. See [the viewport log](interface.json). These are bounded checks of a small game. They cannot rule out every presentation bug or tell whether the rules are easy to understand.
