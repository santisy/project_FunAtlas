[FunAtlas](../README.md) / Research

# What can a game design agent check for itself?

**A playtest can settle a concrete design question.** In one of our games, a single gesture delivered six parcels in a row. After the agent added a shop sign, that gesture failed at the fifth balcony. We could replay the move to verify the fix. We still needed players to tell us whether the extra challenge was fun.

[Play the three games](https://funatlas-night.savoryminnow64.chatgpt.site/play/) · [Follow the six throws](night-delivery/README.md#six-deliveries-with-the-same-throw)

## From player reports to playable games

1. **Can a model recover what a player actually said?** In a puzzle game, one player complained that a mistake meant starting over. The model guessed the player had used undo. In [120 such lookups](companion/findings.md#which-claim-survives-the-comparisons), DeepSeek Flash got 16 right unaided and 120 with access to the matching notes. A plain BM25 keyword search did just as well. The test supplied game names and clues.
2. **Does access to those records improve design advice?** We let an agent choose what to look up. It queried FunAtlas in just 6 of 48 open-ended conversations. We found [no clear advantage over web search alone](agent-search/README.md), even with access to full reviews. The model and tasks differed from the lookup test.
3. **What changes when the agent can play?** Three independent teams built [three one-minute games](night-delivery/README.md). Replays exposed an unrewarded bank shot and a throw lost at the buzzer. [Tracing the screenshots](night-delivery/README.md#the-visual-designer-never-saw-the-game) also showed which team members could see the game.
4. **What can the agent see during a throw?** In a [four-run pilot](night-delivery/vision/README.md), only the two runs with more frequent snapshots identified a brief bounce. All four saw a successful delivery.

## Inspect the implementation

The MCP playtester in this repository checks games that wait for a player’s move. For the real-time physics games, we used a separate browser script to replay timed touch gestures. The [touch inputs and recorded states](night-delivery/README.md#six-deliveries-with-the-same-throw) document those tests.

| Area | Start here |
| --- | --- |
| Collecting and checking sources | [Data pipeline](../scripts/publication/README.md) · [Source audit](companion/quality.md) |
| Local search and agent tools | [MCP server](../scripts/companion/README.md) · [How retrieval works](companion/engine.md) |
| Browser testing | [Connect a turn-based game](../scripts/companion/README.md#playtest-a-build) · [Replay a loss](companion/playtest.md) |
| Earlier evaluations | [480 assignments](companion/README.md) · [Verification commands](companion/validation.md) · [Honey Hop](companion/maker/README.md) |

[Earlier projects and releases](../STUDIO.md)
