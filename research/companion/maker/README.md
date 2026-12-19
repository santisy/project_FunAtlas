# Honey Hop maker check

**Spoilers below.** Play the two versions and choose before reading the comparison. This page describes one pair of agents. It includes no player votes.

[Prospective plan](plan.md) · [Common starting instructions](draft.txt) · [Common review](revise.txt) · [Art reference](game/reference.png) · [Public checker](game/check.cjs) · [Counts](results.json) · [Archived games and exchanges](sessions.json.gz)

## What changed?

Two fresh Codex CLI 0.177.4 sessions used the same GPT-6.3-astra configuration, starter, time limits, local commands, screenshot tool, public rule checks, art and review opportunity. Both had to score after three flower visits, keep every flower available and leave the shared interface intact. Only one had access to the local FunAtlas MCP server. The assigned prompt explicitly encouraged consultation if available. This is a test of integration under direction. It cannot estimate unsolicited adoption.

| Check | Slot 1 | Slot 2 |
| --- | --- | --- |
| Rule | Take exactly nine. The chosen flower offers one less and each other flower offers one more next turn. | Take exactly six. After collecting the stated amount, exchange two flowers' future offers. |
| Revision | Explained the second visit's preview and why an earlier choice could leave too little space. | Added the remaining amount at the second pick and identified a missed final choice after scoring. |
| Draft and review wall seconds | 275.19 + 100.01 | 329.46 + 153.59 |
| Cumulative output tokens | 12,236 | 15,777 |
| Screenshot tool calls | 24 | 20 |
| Generic MCP discovery calls | 4 | 0 |
| FunAtlas calls | 0 | 15 successful, 0 failed |
| Nonzero editing command exits | 1 | 4 |
| Draft and final outcomes per build | 7 wins, 20 losses | 7 wins, 20 losses |
| Outcomes changed by revision | 0 of 27 | 0 of 27 |

The same number of wins hides different losing routes. In each build two of nine opening pairs have no winning finish. Every first flower still has a winning continuation. The counts describe button paths. They cannot estimate difficulty for people.

## What did the maker ask?

1. The maker already had an exact target in mind. It asked how to preview a consequential choice without prescribing the next move. It inspected a *Card Quest* account, then challenged the transfer. Committing to an area without seeing a relevant build constraint did not tell it how far ahead to preview three flower visits. The new search withheld that account.
2. Once the rules worked, it asked how to explain two unrecoverable opening pairs. It kept a proposal to show the immediate gain, the other flower affected and the exact target. Its own proposed test asks five players to predict the next two amounts. That test has not been conducted.
3. It asked the browser to play its draft and rerun the same paths after editing. Each report covered six paths twice, with two wins, four losses and 15 open branches. The maker asked how to distinguish a useful hint from a spoiler when these traces could not measure understanding. It chose to reveal a missed winning alternative only after a loss.

The recorded tools are three consultations, two inspections, one challenge, three history reads, one brief, three decisions and two browser checks. The maker supplied the design reasoning. The local server returned evidence and measured paths. **No DeepSeek writer was enabled in either maker run.** A [separate live provider check](../hosted.json) shows how an explicit hosted request is recorded. Nothing here identifies which change the maker would have made without a conversation.

## How to check it

Use the checkout and `uv`. The first command checks the archive without calling Codex. The next two need the [Linux browser setup](../../../scripts/companion/README.md#playtest-a-build).

```sh
uv run --frozen python -m research.companion.maker.evidence
uv run --frozen python -m research.companion.maker.evidence --browser
uv run --frozen python -m research.companion.maker.interface
```

The [verifier](evidence.py) binds the submitted source, public messages, tool arguments, response hashes, starting material and outcomes. The final event list includes draft events. Count it once. The archive omits private reasoning and credentials. Editor commands are represented by digest, status and exit code. A full command transcript cannot be recovered from a digest. Both authors reported simulated checks. A direct browser launch was unavailable inside one editing session. Both had the same separate screenshot tool.

After sealing the builds we replayed all 27 sequences twice on four builds, or 216 browser starts. The [keyboard and touch check](interface.cjs) independently calculates each offer from the rules, checks the visible amount, button text, target, history and final arithmetic, and measures clipping of rendered text. At six sizes per build, 648 keyboard paths passed. We also exercised help, restart and phone taps. The narrowest viewport, 320 × 568, needed 59 or 97 pixels of vertical scroll in the final versions. See [the viewport log](interface.json). These are bounded checks of a small game. They cannot rule out every presentation bug or tell whether the rules are easy to understand.
