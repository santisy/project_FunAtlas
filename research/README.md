[FunAtlas](../README.md) / Research

# Where should game-making agents improve next?

**We would invest in the way agents observe and evaluate play.** Across separate studies, agents generated mechanics, wrote working games and changed rules after trying them. Their judgments about what a new player would notice were harder to verify.

The evidence below comes from different models and tasks. It suggests a research direction. It cannot rank search, team structure and playtesting on a common scale.

## What the experiments tell us

### 1. When does a game database help?

A library was valuable when we knew exactly which report to look for. In [120 tests with a game name and clues](companion/findings.md#which-claim-survives-the-comparisons), DeepSeek Flash recovered 16 player reactions unaided and all 120 with the matching records. A basic BM25 keyword search did just as well.

Generating a new design was a different task. With web access, GPT-6.3 Astra passed 22 of 24 focused design tests. Adding a specialist database left the outcome unchanged in 70 of 72 comparisons. In [open-ended conversations](agent-search/README.md), the agent rarely consulted a library, even with full reviews available. Neither test showed a consistent benefit over web access alone.

### 2. Who gets to see the feedback?

We asked a solo agent, a programmer with a producer and a team of four to [build games from the same brief](night-delivery/README.md). All three teams independently invented a workable throwing mechanic. They could search the web, but none did.

The producer successfully tested a bounce after the programmer supplied the coordinates. That answered whether the move was possible. The one player who reported back never discovered it. In the four-agent team, the [visual designer received no gameplay screenshots](night-delivery/README.md#the-visual-designer-never-saw-the-game). Adding roles changed which evidence reached each decision. With one game per team, we cannot attribute player preference to the number of agents or a named persona.

### 3. Can an agent tell what a player will experience?

A successful throw can conceal the collision that made it work. In [four runs on the same throw](night-delivery/vision/README.md), only the agents whose frames included contact recognized the bounce. Even those that initially missed it later added rewards for it. Seeing a mechanic and deciding how to improve it are distinct abilities.

**What we would test next.** Hold the game and image budget fixed. Vary when the agent sees the frames. Check its reconstruction against the game log. Then have it predict what a first-time player will discover. Compare those predictions with what players actually do and which version they choose to replay.

[Play the games](https://funatlas-night.savoryminnow64.chatgpt.site/play/) · [Inspect the revisions](https://funatlas-night.savoryminnow64.chatgpt.site/#records)

## Inspect the implementation

The MCP playtester in this repository checks games that wait for a player’s move. For the real-time physics games, we used a separate browser script to replay timed touch gestures. The [touch inputs and recorded states](night-delivery/README.md#six-deliveries-with-the-same-throw) document those tests.

| Area | Start here |
| --- | --- |
| Collecting and checking sources | [Data pipeline](../scripts/publication/README.md) · [Source audit](companion/quality.md) |
| Local search and agent tools | [MCP server](../scripts/companion/README.md) · [How retrieval works](companion/engine.md) |
| Browser testing | [Connect a turn-based game](../scripts/companion/README.md#playtest-a-build) · [Replay a loss](companion/playtest.md) |
| Earlier evaluations | [480 assignments](companion/README.md) · [Verification commands](companion/validation.md) · [Honey Hop](companion/maker/README.md) |

[Earlier projects and releases](../STUDIO.md)
